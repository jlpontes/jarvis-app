"""Módulo "faturas": lê a fatura do cartão, separa o que é gasto e mostra o que vem pela frente."""

import base64
import binascii
from collections import Counter
from datetime import date

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.pdf import is_pdf
from jarvis.core.text import plain
from jarvis.modules.accounts.reader import is_account
from jarvis.modules.accounts.repository import AccountsRepository
from jarvis.modules.cards import migrations
from jarvis.modules.cards.analysis import (
    billed,
    describe,
    insights,
    not_continued,
    open_plans,
    spent,
    total_of,
    upcoming,
)
from jarvis.modules.cards.models import (
    CardItem,
    CardPreview,
    CardsArgs,
    CardsOverview,
    ClassifyArgs,
    ImportStatementArgs,
    Insight,
    ItemKind,
    ReadStatementArgs,
    Statement,
    StatementIdArgs,
    StatementRef,
    StatementTotalArgs,
    StoredItem,
    StoredStatement,
    UpcomingMonth,
)
from jarvis.modules.cards.pdf_reader import read_pdf
from jarvis.modules.cards.reader import CardFile, read_statement
from jarvis.modules.cards.repository import CardsRepository
from jarvis.modules.cards.sorting import REFUNDABLE, SPENDING, sort_line
from jarvis.modules.finance.models import Kind
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.planning.plan import ACROSS, bills_in, month_of, month_paid, pays, shift
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.tasks.models import Priority, TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

COMPARED = 3  # faturas anteriores na média


def _plural(count: int, one: str, many: str) -> str:
    return f"1 {one}" if count == 1 else f"{count} {many}"


def _month(month: str) -> str:
    return f"{month[5:]}/{month[:4]}"


def _content(args: ReadStatementArgs | ImportStatementArgs) -> bytes:
    try:
        return base64.b64decode(args.content, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise JarvisError("O arquivo chegou incompleto. Tente de novo.") from exc


def _open_file(args: ReadStatementArgs | ImportStatementArgs, today: date) -> CardFile:
    data = _content(args)
    read = read_pdf if is_pdf(data) else read_statement
    return read(args.name, data, today, args.due_date)


def _total_text(now: Statement) -> str:
    text = f"{format_brl(now.total_cents)} a pagar"
    if now.total_cents == now.spent_cents:
        return f"{text}, tudo gasto"
    return f"{text}, com {format_brl(now.spent_cents)} de gasto"


def _overview_text(data: CardsOverview, month: str | None) -> str:
    now = data.current
    lines: list[str] = []
    if month and (now is None or month_of(now.due_date) != month):
        ahead = next((m for m in data.upcoming if m.month == month), None)
        lines.append(f"Nenhuma fatura com vencimento em {_month(month)} foi importada.")
        lines.append(
            f"PREVISTO em parcelas já assumidas: {format_brl(ahead.total_cents)}"
            f" ({_plural(ahead.count, 'parcela', 'parcelas')})."
            if ahead
            else f"Nenhuma parcela conhecida para {_month(month)}."
        )
    if now is None:
        return (
            "\n".join(lines) or "Nenhuma fatura importada. Traga o arquivo em Finanças → Faturas."
        )
    lines.append(
        f"Fatura {now.card}, vence {now.due_date:%d/%m/%Y}, compras de {now.first_day:%d/%m} a"
        f" {now.last_day:%d/%m}: {_total_text(now)}."
    )
    if now.pending_cents:
        lines.append(
            f"O arquivo também traz {format_brl(now.pending_cents)} pendentes do mês anterior, fora"
            " desse total."
        )
    lines.append(
        "Por categoria: "
        + ", ".join(f"{c.category} {format_brl(c.total_cents)}" for c in now.categories)
        + "."
    )
    places = [m for m in now.merchants if m.kind is ItemKind.purchase][:5]
    if places:
        listed = ", ".join(f"{m.name} {format_brl(m.total_cents)} ({m.count}x)" for m in places)
        lines.append(f"Onde mais gastou: {listed}.")
    for group, title in (("attention", "Vale atenção"), ("review", "Talvez dê para cortar")):
        found = [i for i in data.insights if i.group == group]
        if found:
            lines.append(f"{title}:")
            lines += [f"- {i.title}. {i.detail}" for i in found]
    if data.upcoming:
        months = ", ".join(f"{_month(m.month)} {format_brl(m.total_cents)}" for m in data.upcoming)
        lines.append(f"PREVISTO, só parcelas já assumidas, por mês de vencimento: {months}.")
    return "\n".join(lines)


def _newest(statements: list[StoredStatement]) -> list[StoredStatement]:
    """A fatura mais nova de cada cartão."""
    newest: dict[str, StoredStatement] = {}
    for statement in statements:
        newest.setdefault(plain(statement.card), statement)
    return list(newest.values())


def installments_ahead(ctx: Context) -> list[UpcomingMonth]:
    """PREVISTO: as parcelas já assumidas, por mês de vencimento da fatura."""
    repo = CardsRepository(ctx.db)
    latest = [(s, repo.items(s.id)) for s in _newest(repo.statements())]
    return upcoming(latest, month_of(ctx.today))


def loans_due(ctx: Context) -> dict[str, int]:
    """O dinheiro adiantado cobrado em cada fatura, por mês de vencimento. Não é gasto, então não
    vira lançamento, mas sai do bolso."""
    repo = CardsRepository(ctx.db)
    due: dict[str, int] = {}
    for statement in repo.statements():
        loans = sum(i.amount_cents for i in repo.items(statement.id) if i.kind is ItemKind.loan)
        month = month_of(statement.due_date)
        due[month] = due.get(month, 0) + loans
    return due


class CardsModule(Module):
    name = "faturas"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def ai_context(self, ctx: Context) -> str | None:
        statements = CardsRepository(ctx.db).statements()
        if not statements:
            return None
        data = self._overview(ctx, CardsArgs())
        assert data.current is not None
        now = data.current
        text = (
            f"Última fatura de cartão: {now.card}, vence {now.due_date:%d/%m/%Y},"
            # Sem "a pagar": com essas palavras aqui, a IA local errava pedidos sem nada a ver.
            f" {format_brl(now.spent_cents)} de gasto, total {format_brl(now.total_cents)}"
        )
        if data.upcoming:
            months = ", ".join(
                f"{_month(m.month)} {format_brl(m.total_cents)}" for m in data.upcoming[:6]
            )
            text += f". Parcelas já assumidas (previsão): {months}"
        return text

    @staticmethod
    def _find(ctx: Context, statement_id: int) -> StoredStatement:
        found = next(
            (s for s in CardsRepository(ctx.db).statements() if s.id == statement_id), None
        )
        if found is None:
            raise JarvisError(f"Fatura #{statement_id} não encontrada.")
        return found

    def _overview(self, ctx: Context, args: CardsArgs) -> CardsOverview:
        repo = CardsRepository(ctx.db)
        statements = repo.statements()
        items = {s.id: repo.items(s.id) for s in statements}
        chosen = statements[0] if statements else None
        if args.statement is not None:
            chosen = self._find(ctx, args.statement)
        elif args.month is not None:
            in_month = (s for s in statements if month_of(s.due_date) == args.month)
            chosen = next(in_month, chosen)
        latest = [(s, items[s.id]) for s in _newest(statements)]
        current: Statement | None = None
        found: list[Insight] = []
        if chosen is not None:
            older = [
                s
                for s in statements
                if plain(s.card) == plain(chosen.card) and s.due_date < chosen.due_date
            ][:COMPARED]
            before = [items[s.id] for s in older]
            follows = shift(month_of(chosen.due_date), -1)
            previous = next((s for s in older if month_of(s.due_date) == follows), None)
            last_month = items[previous.id] if previous else ()
            current = describe(chosen, items[chosen.id], last_month)
            budgets = PlanningRepository(ctx.db).budgets()
            found = insights(chosen, items[chosen.id], before, budgets)
            if gone := not_continued(last_month, items[chosen.id]):
                found.insert(0, gone)
        now = month_of(ctx.today)
        plans = [p for s, its in latest for p in open_plans(s, its) if p.last_month >= now]
        return CardsOverview(
            statements=[
                StatementRef(
                    id=s.id,
                    card=s.card,
                    due_date=s.due_date,
                    spent_cents=spent(items[s.id]),
                    total_cents=total_of(s, items[s.id]),
                )
                for s in statements
            ],
            current=current,
            upcoming=upcoming(latest, now),
            plans=sorted(plans, key=lambda p: (-p.remaining_cents, p.name)),
            insights=found,
        )

    @action(
        "resumo",
        "Fatura do cartão: gasto por categoria e lugar, o que vale cortar e as parcelas dos"
        " próximos meses. month = mês do vencimento (padrão: a última fatura)",
        args=CardsArgs,
        result=CardsOverview,
        text_arg="month",
        needs_ok=False,
        reads=True,
    )
    def resumo(self, ctx: Context, args: CardsArgs) -> Response[CardsOverview]:
        data = self._overview(ctx, args)
        return Response.success(_overview_text(data, args.month), data)

    @action(
        "ler",
        "Mostra o que a fatura tem, sem gravar nada",
        args=ReadStatementArgs,
        result=CardPreview,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def ler(self, ctx: Context, args: ReadStatementArgs) -> Response[CardPreview]:
        if not args.is_card and is_account(_content(args)):
            empty = CardPreview(
                card="", due_date=None, items=[], spent_cents=0, repeated=[], skipped=[]
            )
            text = "É o extrato da conta, e não uma fatura."
            return Response.success(text, empty.model_copy(update={"account": True}))
        read = _open_file(args, ctx.today)
        repo = CardsRepository(ctx.db)
        learned = repo.learned()
        items = [sort_line(line, learned) for line in read.lines]
        card = args.card or self._known_card(repo, read.card)
        known = next(
            (s for s in repo.statements() if s.card == card and s.due_date == read.due_date), None
        )
        old = Counter(_same(i) for i in repo.items(known.id)) if known else Counter[object]()
        taken: set[int] = set()
        repeated: list[str] = []
        for item in items:
            if old[_same(item)] > 0:
                old[_same(item)] -= 1
            elif item.kind in SPENDING and (match := self._already(ctx, item, taken)):
                taken.add(match[0])
                repeated.append(match[1])
        data = CardPreview(
            card=card,
            due_date=read.due_date,
            items=items,
            spent_cents=sum(i.amount_cents for i in items if i.kind in SPENDING),
            repeated=repeated,
            skipped=read.skipped,
            total_cents=billed(items),
            stated_cents=read.stated_cents,
        )
        text = (
            f"{_plural(len(items), 'linha', 'linhas')}, {format_brl(data.total_cents)} a pagar,"
            f" com {format_brl(data.spent_cents)} de gasto."
        )
        return Response.success(text, data)

    @staticmethod
    def _known_card(repo: CardsRepository, name: str) -> str:
        """ "nubank" e "Nubank" são o mesmo cartão."""
        return next((s.card for s in repo.statements() if plain(s.card) == plain(name)), name)

    @staticmethod
    def _already(ctx: Context, item: CardItem, taken: set[int]) -> tuple[int, str] | None:
        """O lançamento que a pessoa já fez para esta compra, inclusive ao pagar uma conta fixa
        com outro valor ou noutro dia do mês."""
        repo = CardsRepository(ctx.db)
        taken = taken | AccountsRepository(ctx.db).attached()  # saiu da conta, e não do cartão
        if match := repo.matching(item, taken):
            return match
        if item.kind is not ItemKind.purchase or item.installment:
            return None
        planning = PlanningRepository(ctx.db)
        aliases, attached = planning.aliases(), repo.attached() | taken
        rows = {row.id: row for row in planning.bills()}
        same = {
            row.id: month_paid(row.day, item.date)
            for row in rows.values()
            if row.kind is Kind.expense
            and pays(row, item.name, item.amount_cents, aliases) is not None
        }
        own = month_of(item.date)
        for month in (own, shift(own, -1), shift(own, 1)) if same else ():
            for bill in bills_in(ctx, month):
                paid_by = bill.transaction_id
                if bill.id not in same or paid_by is None or paid_by in attached:
                    continue
                payment = TransactionRepository(ctx.db).find(paid_by)
                # Do mesmo mês da conta; ou paga com atraso, mas quase no dia desta compra.
                near = payment and abs(payment.date - item.date) <= ACROSS
                if same[bill.id] == month or near:
                    return paid_by, bill.name
        return None

    @staticmethod
    def _transaction(ctx: Context, item: CardItem) -> int:
        """Cria em Finanças o lançamento de uma linha da fatura."""
        name = item.name
        if item.installments:
            name = f"{name} ({item.installment}/{item.installments})"
        refund = item.amount_cents < 0
        created = TransactionRepository(ctx.db).add(
            Kind.income if refund else Kind.expense,
            abs(item.amount_cents),
            (f"Estorno: {name}" if refund else name)[:200],
            item.category,
            item.date,
            ctx.now,
        )
        return created.id

    @staticmethod
    def _drop_transaction(ctx: Context, item: StoredItem) -> None:
        if item.owned and item.transaction_id is not None:
            TransactionRepository(ctx.db).remove(item.transaction_id)

    @action(
        "importar",
        "Grava a fatura e lança as compras em Finanças",
        args=ImportStatementArgs,
        result=CardsOverview,
        for_ai=False,
    )
    def importar(self, ctx: Context, args: ImportStatementArgs) -> Response[CardsOverview]:
        if not args.is_card and is_account(_content(args)):
            raise JarvisError("Isto é o extrato da conta, e não uma fatura de cartão.")
        read = _open_file(args, ctx.today)
        repo = CardsRepository(ctx.db)
        new = 0
        with ctx.db.transaction():
            learned = repo.learned()
            card = self._known_card(repo, args.card)
            self._refuse_twice(repo, read, card, args.due_date)
            statement_id = repo.put_statement(card, args.due_date, ctx.now)
            stored = repo.items(statement_id)
            # Igual ao que já estava: fica como está, com as correções. Sumiu do arquivo: sai.
            wanted = Counter(_same(sort_line(line, learned)) for line in read.lines)
            for item in stored:
                if wanted[_same(item)] > 0:
                    wanted[_same(item)] -= 1
                else:
                    self._drop_transaction(ctx, item)
                    repo.remove_item(item.id)
            for line in read.lines:
                item = sort_line(line, learned)
                if wanted[_same(item)] <= 0:
                    continue
                wanted[_same(item)] -= 1
                new += 1
                transaction_id, owned = None, False
                if item.kind in SPENDING:
                    if match := self._already(ctx, item, set()):
                        transaction_id = match[0]
                        PlanningRepository(ctx.db).disown(transaction_id)
                    else:
                        transaction_id, owned = self._transaction(ctx, item), True
                repo.add_item(statement_id, item, transaction_id, owned)
            counted = billed(repo.items(statement_id))
            if stored and billed(stored) != counted:
                # A fatura cresceu: o total conferido era o da antiga.
                repo.set_total(statement_id, None, checked=False)
            bank = to_cents(args.bank_total) if args.bank_total else read.stated_cents
            if bank is not None:  # vale o que o banco cobra
                repo.set_total(statement_id, None if bank == counted else bank, checked=True)
            if args.remind:
                self._remind(ctx, card, args.due_date)
        data = self._overview(ctx, CardsArgs(statement=statement_id))
        assert data.current is not None
        text = f"Fatura {card}: {_total_text(data.current)}."
        if stored:
            text = f"Fatura {card} atualizada: {_plural(new, 'linha nova', 'linhas novas')}."
        return Response.success(text, data)

    @staticmethod
    def _refuse_twice(repo: CardsRepository, read: CardFile, card: str, due_date: date) -> None:
        """A mesma fatura com outro vencimento ou outro nome de cartão dobraria todos os gastos.
        O PDF e o CSV escrevem os lugares de jeitos diferentes: valem dia, valor e parcela."""
        lines = Counter((li.date, li.cents, (li.installment or (None,))[0]) for li in read.lines)
        for old in repo.statements():
            if old.card == card and old.due_date == due_date:
                continue
            before = Counter((i.date, i.amount_cents, i.installment) for i in repo.items(old.id))
            repeated = lines & before
            if repeated.total() * 2 > lines.total():
                raise JarvisError(
                    f"Esta fatura já foi trazida: {old.card}, vence {old.due_date:%d/%m/%Y}."
                    " Para trocar o cartão ou o vencimento, apague aquela e traga de novo."
                )

    @staticmethod
    def _remind(ctx: Context, card: str, due_date: date) -> None:
        if due_date < ctx.today:
            return
        title = f"Pagar a fatura {card}"
        tasks = TaskRepository(ctx.db)
        known = tasks.list(TaskFilter.all, ctx.today)  # já concluída: a fatura está paga
        if not any(t.title == title and t.due_date == due_date for t in known):
            tasks.add(title, due_date, Priority.high, ctx.now)

    @action(
        "classificar",
        "Muda a categoria de um lugar em todas as faturas, ou diz que não é gasto. Vale para as"
        " próximas",
        args=ClassifyArgs,
        result=CardsOverview,
        for_ai=False,
    )
    def classificar(self, ctx: Context, args: ClassifyArgs) -> Response[CardsOverview]:
        repo = CardsRepository(ctx.db)
        money = TransactionRepository(ctx.db)
        with ctx.db.transaction():
            items = [i for i in repo.of_merchant(args.merchant) if i.kind in REFUNDABLE]
            if not items:
                raise JarvisError("Não achei esse lugar nas faturas.")
            for item in items:
                if args.category is None:
                    self._drop_transaction(ctx, item)
                    item.kind, item.transaction_id, item.owned = ItemKind.aside, None, False
                else:
                    spent = ItemKind.refund if item.amount_cents < 0 else ItemKind.purchase
                    moved = item.kind is not spent
                    item.kind, item.category = spent, args.category
                    linked = money.find(item.transaction_id) if item.transaction_id else None
                    if linked is not None:
                        money.replace(linked.model_copy(update={"category": args.category}))
                    elif moved and (match := self._already(ctx, item, set())):
                        item.transaction_id, item.owned = match[0], False
                        PlanningRepository(ctx.db).disown(match[0])
                        manual = money.find(match[0])
                        assert manual is not None
                        money.replace(manual.model_copy(update={"category": args.category}))
                    elif moved:
                        item.transaction_id, item.owned = self._transaction(ctx, item), True
                repo.classify(item)
        name = items[0].name
        text = f"{name}: {args.category}." if args.category else f"{name} fica fora do gasto."
        latest = max(items, key=lambda i: i.statement_id)
        return Response.success(
            f"{text} Vale para as próximas faturas.",
            self._overview(ctx, CardsArgs(statement=latest.statement_id)),
        )

    @action(
        "corrigir_total",
        "Compara o total a pagar de uma fatura com o que o banco mostra, e fica com o do banco. O"
        " gasto não muda",
        args=StatementTotalArgs,
        result=CardsOverview,
        for_ai=False,
    )
    def corrigir_total(self, ctx: Context, args: StatementTotalArgs) -> Response[CardsOverview]:
        statement = self._find(ctx, args.id)
        repo = CardsRepository(ctx.db)
        cents = None if args.amount is None else to_cents(args.amount)
        same = cents == billed(repo.items(statement.id))
        repo.set_total(statement.id, None if same else cents, checked=cents is not None)
        data = self._overview(ctx, CardsArgs(statement=statement.id))
        assert data.current is not None
        text = f"Fatura {statement.card}: {format_brl(data.current.total_cents)} a pagar."
        if same:
            text = f"Fatura {statement.card}: confere com o banco."
        return Response.success(text, data)

    @action(
        "remover",
        "Apaga uma fatura e os lançamentos que ela criou. O que foi lançado à mão fica",
        args=StatementIdArgs,
        result=CardsOverview,
        text_arg="id",
        for_ai=False,
    )
    def remover(self, ctx: Context, args: StatementIdArgs) -> Response[CardsOverview]:
        repo = CardsRepository(ctx.db)
        with ctx.db.transaction():
            statement = self._find(ctx, args.id)
            for item in repo.items(statement.id):
                self._drop_transaction(ctx, item)
            repo.remove_statement(statement.id)
        return Response.success(
            f"Fatura {statement.card} de {statement.due_date:%d/%m/%Y} apagada.",
            self._overview(ctx, CardsArgs()),
        )


def _same(item: CardItem) -> tuple[date | None, str, int, int | None]:
    """O que diz que duas linhas são a mesma. A data de uma parcela velha depende da primeira compra
    da fatura (`reader._in_cycle`), que muda quando o arquivo cresce: ela fica de fora."""
    later = (item.installment or 1) > 1
    return None if later else item.date, item.title, item.amount_cents, item.installment
