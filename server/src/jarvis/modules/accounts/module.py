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
from jarvis.modules.accounts.repository import AccountsRepository, NewLine
from jarvis.modules.accounts.sorting import describe, is_salary, is_yield, kind_of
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
_ELSEWHERE = re.compile(r"\b(dinheiro|credito|cartao)\b")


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

    def find(self, row: AccountRow, description: str) -> Transaction | None:
        kind = Kind.income if row.cents > 0 else Kind.expense
        near = [
            t
            for t in self._money.near(kind, abs(row.cents), row.date, MARGIN)
            if t.id not in self._taken and not _ELSEWHERE.search(plain(t.description))
        ]
        # Entre dois do mesmo valor, o de nome parecido; senão, o do dia mais perto.
        near.sort(key=lambda t: not resembles(t.description, description))
        found = near[0] if near else self._bill(kind, row, description)
        if found is not None:
            self._taken.add(found.id)
        return found

    def skip(self, transaction_id: int) -> None:
        """O que este extrato acabou de criar não é "já lançado": dois cafés iguais são dois."""
        self._taken.add(transaction_id)

    def _bill(self, kind: Kind, row: AccountRow, description: str) -> Transaction | None:
        """Uma conta fixa marcada como paga pelo valor esperado, quando o banco diz outro."""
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


def _lines(ctx: Context, read: AccountFile, account: str) -> list[AccountLine]:
    repo, money = AccountsRepository(ctx.db), TransactionRepository(ctx.db)
    keys, bank_ids = repo.seen(account)
    learned, matcher = repo.learned(), _Matcher(ctx)
    lines: list[AccountLine] = []
    for index, (row, key) in enumerate(zip(read.rows, keys_of(read.rows), strict=True)):
        description = describe(row.title, row.cents)
        kind = learned.get((place_key(description), row.cents > 0)) or kind_of(row.title)
        state, known = LineState.new, None
        long_id = row.bank_id if row.bank_id and len(row.bank_id) >= LONG_ID else None
        if key in keys or long_id in bank_ids:
            state = LineState.imported
        elif kind is LineKind.counts and (known := matcher.find(row, description)):
            state = LineState.known
        lines.append(
            AccountLine(
                index=index,
                date=row.date,
                title=row.title,
                description=description,
                amount_cents=row.cents,
                kind=kind,
                category=known.category if known else _category(money, row, description),
                state=state,
                known_as=known.description if known else None,
            )
        )
    return lines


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
        """ "nubank" e "Nubank" são a mesma conta. Um arquivo sem nome é da última que veio."""
        accounts = [i.account for i in AccountsRepository(ctx.db).imports()]
        if name == "Conta" and accounts:
            return accounts[0]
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
        days = [row.date for row in read.rows]
        data = AccountPreview(
            account=account,
            first_day=min(days),
            last_day=max(days),
            lines=_lines(ctx, read, account),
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
            lines = [li for li in _lines(ctx, read, account) if li.state is not LineState.imported]
            if not lines:
                return Response.success("Nada de novo: tudo isto já estava aqui.", repo.imports())
            days, keys = [row.date for row in read.rows], keys_of(read.rows)
            import_id = repo.add_import(account, min(days), max(days), ctx.now)
            matcher, created = _Matcher(ctx), 0
            for line in lines:
                row, flipped = read.rows[line.index], line.index in flip
                kind = line.kind
                if flipped:
                    kind = LineKind.own if kind is LineKind.counts else LineKind.counts
                found = matcher.find(row, line.description) if kind is LineKind.counts else None
                transaction_id = found.id if found else None
                if found:
                    PlanningRepository(ctx.db).disown(found.id)
                elif kind is LineKind.counts:
                    transaction_id, created = self._transaction(ctx, line), created + 1
                    matcher.skip(transaction_id)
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
                        kind=kind,
                        chosen=flipped,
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
