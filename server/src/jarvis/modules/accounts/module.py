"""Módulo "extrato": traz o extrato da conta por arquivo e lança só o que ainda falta.

Pagamento de fatura e aplicações ficam fora da conta: as compras vêm da fatura, e o que foi
aplicado só mudou de lugar.
"""

import base64
import binascii
import re
from datetime import date, timedelta

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.accounts import migrations
from jarvis.modules.accounts.models import (
    AccountImport,
    AccountLine,
    AccountPreview,
    ImportAccountArgs,
    ImportIdArgs,
    LineKind,
    LineState,
    NoArgs,
    ReadAccountArgs,
)
from jarvis.modules.accounts.reader import AccountFile, AccountRow, keys_of, read_account
from jarvis.modules.accounts.repository import AccountsRepository, NewLine, OldLine
from jarvis.modules.accounts.sorting import describe, is_salary, is_yield, kind_of, says_who
from jarvis.modules.cards.repository import CardsRepository
from jarvis.modules.finance.models import Kind, Transaction
from jarvis.modules.finance.module import category_for
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.places import place_key, resembles
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.planning.plan import ACROSS, bills_in, month_of, pays, shift
from jarvis.modules.planning.repository import PlanningRepository

MARGIN = timedelta(days=3)  # entre o dia em que a pessoa anotou e o do banco
LONG_ID = 20  # um identificador deste tamanho é único de verdade
# "Pão, dinheiro" e "Tênis, crédito" não saíram da conta.
_ELSEWHERE = re.compile(
    r"(?<!\bdo)(?<!\bde)[ ,]\s*((no|em) )?"
    r"(dinheiro|credito|cartao( de credito)?( (?!d[eo]\b)\w+)?)$"
)


def _open(args: ReadAccountArgs, today: date) -> AccountFile:
    try:
        data = base64.b64decode(args.content, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise JarvisError("O arquivo chegou incompleto. Tente de novo.") from exc
    return read_account(args.name, data, today)


class _Matcher:
    """Reconhece os lançamentos que a pessoa já tinha feito. Cada um serve a uma linha só."""

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx
        self._money = TransactionRepository(ctx.db)
        self._planning = PlanningRepository(ctx.db)
        self._taken = CardsRepository(ctx.db).attached() | AccountsRepository(ctx.db).attached()
        self._bills = self._planning.bills()
        self._aliases = self._planning.aliases()

    def match(self, rows: list[tuple[int, AccountRow, str]]) -> dict[int, Transaction]:
        """Pela posição da linha. Primeiro os de nome parecido, para uma linha não tomar o
        lançamento que é da outra; depois os de mesmo valor; por fim as contas fixas."""
        found: dict[int, Transaction] = {}
        for find in (self._same_name, self._same_value, self._bill):
            for index, row, description in rows:
                if index not in found and (item := find(row, description)):
                    self._taken.add(item.id)
                    found[index] = item
        return found

    def _near(self, row: AccountRow) -> list[Transaction]:
        kind = Kind.income if row.cents > 0 else Kind.expense
        return [
            t
            for t in self._money.near(kind, abs(row.cents), row.date, MARGIN)
            if t.id not in self._taken and not _ELSEWHERE.search(plain(t.description))
        ]

    def _same_name(self, row: AccountRow, description: str) -> Transaction | None:
        return next((t for t in self._near(row) if resembles(t.description, description)), None)

    def _same_value(self, row: AccountRow, _: str) -> Transaction | None:
        return next(iter(self._near(row)), None)

    def _bill(self, row: AccountRow, description: str) -> Transaction | None:
        """Uma conta fixa marcada como paga pelo valor esperado, quando o banco diz outro."""
        kind = Kind.income if row.cents > 0 else Kind.expense
        mine = {
            bill.id
            for bill in self._bills
            if bill.kind is kind
            and pays(bill, description, abs(row.cents), self._aliases) is not None
        }
        own = month_of(row.date)
        for month in (own, shift(own, -1), shift(own, 1)) if mine else ():
            for bill in bills_in(self._ctx, month):
                if bill.id not in mine or bill.transaction_id is None:
                    continue
                paid = self._money.find(bill.transaction_id)
                if paid and paid.id not in self._taken and abs(paid.date - row.date) <= ACROSS:
                    return paid
        return None


def _long(bank_id: str | None) -> bool:
    return bank_id is not None and len(bank_id) >= LONG_ID


def _came(ctx: Context, read: AccountFile, account: str) -> tuple[set[int], set[int]]:
    """(as linhas que já vieram, as que parecem já ter vindo com outro nome ou formato)."""
    repo = AccountsRepository(ctx.db)
    keys, bank_ids = repo.seen(account)
    came: set[int] = set()
    matched: set[str] = set()
    for index, (row, key) in enumerate(zip(read.rows, keys_of(read.rows), strict=True)):
        if key in keys or (_long(row.bank_id) and (row.bank_id, row.cents) in bank_ids):
            came.add(index)
            matched.add(key)
    days = [row.date for row in read.rows]
    old = [
        line
        for line in repo.between(min(days), max(days))
        if not (line.account == account and line.key in matched)
    ]
    spans = [(i.first_day, i.last_day) for i in repo.imports()]
    covered = {
        index
        for index, row in enumerate(read.rows)
        if index not in came and any(first <= row.date <= last for first, last in spans)
    }

    def same(row: AccountRow, line: OldLine) -> bool:
        if (row.date, row.cents) != (line.date, line.cents):
            return False
        if _long(row.bank_id) and _long(line.bank_id):
            return row.bank_id == line.bank_id
        # Duas contas têm valores iguais no mesmo dia. O nome também precisa ser parecido.
        name = describe(row.title, row.cents)
        return line.account == account or resembles(line.description, name)

    twins: set[int] = set()
    for index in sorted(covered):
        if line := next((line for line in old if same(read.rows[index], line)), None):
            old.remove(line)
            twins.add(index)
    # O rendimento de centavos é igual em qualquer conta: sozinho não diz nada.
    telling = {index for index in covered if not is_yield(read.rows[index].title)}
    # Uma coincidência acontece. Quase todas, nos dias que já tinham vindo, é o mesmo extrato.
    alike = len(twins & telling)
    return came, twins if alike >= 2 and alike * 2 > len(telling) else set()


def _lines(
    ctx: Context, read: AccountFile, account: str, flip: set[int], apart: set[int]
) -> tuple[list[AccountLine], dict[int, Transaction]]:
    """As linhas com o que a pessoa trocou, e o lançamento que cada uma já tinha."""
    sure, twins = _came(ctx, read, account)
    came, learned = sure | (twins - apart), AccountsRepository(ctx.db).learned()
    names = [describe(row.title, row.cents) for row in read.rows]
    kinds: list[LineKind] = []
    for index, (row, name) in enumerate(zip(read.rows, names, strict=True)):
        choice = learned.get((place_key(name), row.cents > 0)) if says_who(name) else None
        kind = choice or kind_of(row.title)
        if index in flip:
            kind = LineKind.own if kind is LineKind.counts else LineKind.counts
        kinds.append(kind)
    known = _Matcher(ctx).match(
        [
            (index, row, names[index])
            for index, row in enumerate(read.rows)
            if index not in came and kinds[index] is LineKind.counts
        ]
    )
    # "Não é o mesmo": a linha entra à parte, e o lançamento não passa para outra.
    known = {index: item for index, item in known.items() if index not in apart}
    money = TransactionRepository(ctx.db)
    lines: list[AccountLine] = []
    for index, row in enumerate(read.rows):
        same = known.get(index)
        state = LineState.known if same else LineState.new
        lines.append(
            AccountLine(
                index=index,
                date=row.date,
                title=row.title,
                description=names[index],
                amount_cents=row.cents,
                kind=kinds[index],
                category=same.category if same else _category(money, row, names[index]),
                state=LineState.imported if index in came else state,
                known_as=same.description if same else None,
                guessed=index in twins,
            )
        )
    return lines, known


def _category(money: TransactionRepository, row: AccountRow, description: str) -> str:
    if row.cents > 0 and is_salary(row.title):
        return "salário"
    if row.cents > 0 and is_yield(row.title):
        return "rendimentos"
    return category_for(money, Kind.income if row.cents > 0 else Kind.expense, description)


def _plural(count: int, one: str, many: str) -> str:
    return f"1 {one}" if count == 1 else f"{count} {many}"


class AccountsModule(Module):
    name = "extrato"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    @staticmethod
    def _known_account(ctx: Context, name: str) -> str:
        """ "nubank" e "Nubank" são a mesma conta."""
        accounts = [i.account for i in AccountsRepository(ctx.db).imports()]
        return next((a for a in accounts if plain(a) == plain(name)), name)

    @action(
        "listar",
        "Os extratos da conta que já vieram",
        args=NoArgs,
        result=list[AccountImport],
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def listar(self, ctx: Context, args: NoArgs) -> Response[list[AccountImport]]:
        found = AccountsRepository(ctx.db).imports()
        text = "\n".join(f"{i.account}, {i.first_day:%d/%m} a {i.last_day:%d/%m/%Y}" for i in found)
        return Response.success(text or "Nenhum extrato ainda.", found)

    @action(
        "ler",
        "Mostra o que o extrato tem, sem gravar nada",
        args=ReadAccountArgs,
        result=AccountPreview,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def ler(self, ctx: Context, args: ReadAccountArgs) -> Response[AccountPreview]:
        read = _open(args, ctx.today)
        account = self._known_account(ctx, read.account)
        accounts = {i.account for i in AccountsRepository(ctx.db).imports()}
        if account == "Conta" and len(accounts) == 1:  # o arquivo não diz de quem é: sugere
            account = accounts.pop()
        days = [row.date for row in read.rows]
        data = AccountPreview(
            account=account,
            first_day=min(days),
            last_day=max(days),
            lines=_lines(ctx, read, account, set(), set())[0],
            skipped=read.skipped,
        )
        return Response.success(f"{_plural(len(days), 'linha', 'linhas')}.", data)

    @action(
        "importar",
        "Lança em Finanças o que o extrato traz de novo",
        args=ImportAccountArgs,
        result=list[AccountImport],
        for_ai=False,
    )
    def importar(self, ctx: Context, args: ImportAccountArgs) -> Response[list[AccountImport]]:
        read = _open(args, ctx.today)
        account = self._known_account(ctx, args.account)
        repo, flip = AccountsRepository(ctx.db), set(args.flip)
        with ctx.db.transaction():
            every, known = _lines(ctx, read, account, flip, set(args.apart))
            lines = [li for li in every if li.state is not LineState.imported]
            if not lines:
                return Response.success("Nada de novo: tudo isto já estava aqui.", repo.imports())
            days, keys = [row.date for row in read.rows], keys_of(read.rows)
            import_id = repo.add_import(account, min(days), max(days), ctx.now)
            created = 0
            for line in lines:
                row, found = read.rows[line.index], known.get(line.index)
                transaction_id = found.id if found else None
                if found:
                    PlanningRepository(ctx.db).disown(found.id)
                elif line.kind is LineKind.counts:
                    transaction_id, created = self._transaction(ctx, line), created + 1
                repo.add_line(
                    import_id,
                    account,
                    NewLine(
                        key=keys[line.index],
                        bank_id=row.bank_id,
                        date=row.date,
                        title=row.title,
                        description=line.description,
                        place=place_key(line.description),
                        cents=row.cents,
                        kind=line.kind,
                        chosen=line.index in flip,
                        transaction_id=transaction_id,
                        owned=found is None and transaction_id is not None,
                    ),
                )
        text = f"Extrato {account}: {_plural(created, 'lançamento novo', 'lançamentos novos')}."
        return Response.success(text, repo.imports())

    @staticmethod
    def _transaction(ctx: Context, line: AccountLine) -> int:
        created = TransactionRepository(ctx.db).add(
            Kind.income if line.amount_cents > 0 else Kind.expense,
            abs(line.amount_cents),
            line.description,
            line.category,
            line.date,
            ctx.now,
        )
        return created.id

    @action(
        "remover",
        "Apaga um extrato e os lançamentos que ele criou. O que foi lançado à mão fica",
        args=ImportIdArgs,
        result=list[AccountImport],
        text_arg="id",
        for_ai=False,
    )
    def remover(self, ctx: Context, args: ImportIdArgs) -> Response[list[AccountImport]]:
        repo, money = AccountsRepository(ctx.db), TransactionRepository(ctx.db)
        found = next((i for i in repo.imports() if i.id == args.id), None)
        if found is None:
            raise JarvisError(f"Extrato #{args.id} não encontrado.")
        with ctx.db.transaction():
            owned = [money.find(i) for i in repo.owned(found.id)]
            for item in owned:
                if item is not None:
                    money.remove(item.id)
            repo.remove_import(found.id)
        total = sum(t.amount_cents for t in owned if t and t.kind is Kind.expense)
        period = f"{found.first_day:%d/%m} a {found.last_day:%d/%m/%Y}"
        return Response.success(
            f"Extrato {found.account} de {period} apagado, com {format_brl(total)} em gastos.",
            repo.imports(),
        )
