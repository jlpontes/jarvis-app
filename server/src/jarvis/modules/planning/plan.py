"""As contas do planejamento. O que é previsto ou projetado nunca se mistura com o que aconteceu."""

import math
from calendar import monthrange
from collections.abc import Mapping
from datetime import date, timedelta

from jarvis.core.module import Context
from jarvis.core.text import plain
from jarvis.modules.finance.models import Kind, Transaction
from jarvis.modules.finance.places import is_installment, place_key, resembles
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.planning.models import Bill, Budget, Freedom, Lookalike, MonthFlow, Overview
from jarvis.modules.planning.repository import BillRow, PlanningRepository

AVERAGE_OF = 3  # meses completos na média do custo de vida
FIRST_DAYS = 5  # quem começou a anotar até este dia tem o mês inteiro
SHOWN_MONTHS = 6
# Uma conta aparece em Meu dia um pouco antes de vencer e não some logo depois.
SOON = timedelta(days=3)
LATE = timedelta(days=15)
NEAR = 0.1  # uma conta varia pouco de um mês para o outro
# Salário do dia 1º que cai no dia 30, aluguel do dia 30 pago no dia 2: vale o vencimento ao lado.
ACROSS = timedelta(days=5)
EARLY = timedelta(days=7)  # "paguei", com a deste mês já paga: é a próxima, se vence logo
NEAR_DUE = timedelta(days=10)  # um valor igual, com outro nome, a esta distância é suspeito


def month_of(day: date) -> str:
    return f"{day:%Y-%m}"


def shift(month: str, count: int) -> str:
    index = int(month[:4]) * 12 + int(month[5:]) - 1 + count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def day_in(month: str, day: int) -> date:
    """O dia 31 vira o último dia nos meses mais curtos."""
    year, number = int(month[:4]), int(month[5:])
    return date(year, number, min(day, monthrange(year, number)[1]))


def month_paid(day: int, paid_on: date) -> str:
    """O mês da conta que vence no dia `day` a que um pagamento feito em `paid_on` se refere."""
    own = month_of(paid_on)
    near = min((shift(own, i) for i in (-1, 0, 1)), key=lambda m: abs(day_in(m, day) - paid_on))
    return near if abs(day_in(near, day) - paid_on) <= ACROSS else own


def pays(row: BillRow, name: str, cents: int, aliases: Mapping[str, int]) -> int | None:
    """Este lançamento paga esta conta? 0: nome igual. 1: confirmado antes, sem mudar demais de
    valor ("Pix" serve para muita coisa). 2: nome parecido e valor perto do esperado."""
    if plain(name) == plain(row.name):
        return 0
    if aliases.get(place_key(name)) == row.id:
        return 1 if row.amount_cents <= cents * 2 and cents <= row.amount_cents * 2 else None
    near = abs(cents - row.amount_cents) <= row.amount_cents * NEAR
    return 2 if near and not is_installment(name) and resembles(row.name, name) else None


def _payers(
    ctx: Context, month: str, rows: list[BillRow]
) -> tuple[dict[int, list[Transaction]], list[Transaction]]:
    """Os lançamentos soltos que pagariam cada conta neste mês, e os que não são de nenhuma.
    "Internet celular" é da conta com esse nome, e não da conta "Internet"."""
    repo, money = PlanningRepository(ctx.db), TransactionRepository(ctx.db)
    linked, aliases, refusals = repo.linked(active=True), repo.aliases(), repo.refusals()
    found: dict[int, list[Transaction]] = {row.id: [] for row in rows}
    strays: list[Transaction] = []
    for item in (t for i in (-1, 0, 1) for t in money.list_month(shift(month, i))):
        if item.id in linked:
            continue
        fits = {
            row.id: rank
            for row in rows
            if row.kind is item.kind and (row.id, item.id) not in refusals
            for rank in [pays(row, item.description, item.amount_cents, aliases)]
            if rank is not None
        }
        if not fits:
            strays.append(item)
        for row in rows:
            best = row.id in fits and fits[row.id] == min(fits.values())
            if best and month_paid(row.day, item.date) == month:
                found[row.id].append(item)
    return found, strays


def bills_in(ctx: Context, month: str, also: int | None = None) -> list[Bill]:
    """As contas do mês. Um lançamento solto que é claramente dela também conta como pagamento.
    `also`: uma conta para incluir mesmo que tenha sido cadastrada depois."""
    repo = PlanningRepository(ctx.db)
    paid, refusals = repo.paid(month), repo.refusals()
    rows = repo.bills()  # uma leitura só: outra tela pode criar uma conta enquanto isto roda
    payers, strays = _payers(ctx, month, rows)
    used: set[int] = set()
    result: list[Bill] = []
    for row in rows:
        if month < row.first_month and row.id not in paid and row.id != also:
            continue
        found = paid.get(row.id)
        if found is None:
            mine = [t for t in payers[row.id] if t.id not in used]
            if mine:
                best = min(mine, key=lambda t: abs(t.amount_cents - row.amount_cents))
                used.add(best.id)  # um lançamento paga uma conta só
                found = best.id, best.amount_cents
        due = day_in(month, row.day)
        same = [
            t
            for t in strays
            if found is None
            and t.kind is row.kind
            and t.amount_cents == row.amount_cents
            and abs(t.date - due) <= NEAR_DUE
            and month_paid(row.day, t.date) == month
            and not is_installment(t.description)
            and (row.id, t.id) not in refusals
        ]
        alike = same[0] if len(same) == 1 else None  # com dois candidatos seria chute
        result.append(
            Bill(
                id=row.id,
                name=row.name,
                kind=row.kind,
                amount_cents=row.amount_cents,
                category=row.category,
                day=row.day,
                month=month,
                due_date=due,
                paid_cents=found[1] if found else None,
                on_card=row.on_card,
                transaction_id=found[0] if found else None,
                lookalike=Lookalike(
                    id=alike.id, description=alike.description, amount_cents=alike.amount_cents
                )
                if alike
                else None,
            )
        )
    return sorted(result, key=lambda bill: (bill.due_date, bill.id))


def open_bills(ctx: Context) -> list[Bill]:
    """O que pede atenção agora: vence em breve, ou venceu há pouco e segue em aberto."""
    now = month_of(ctx.today)
    return [
        bill
        for month in (shift(now, -1), now, shift(now, 1))
        for bill in bills_in(ctx, month)
        if bill.paid_cents is None
        and bill.kind is Kind.expense
        and not bill.on_card
        and ctx.today - LATE <= bill.due_date <= ctx.today + SOON
    ]


def flow(ctx: Context, month: str) -> MonthFlow:
    repo = TransactionRepository(ctx.db)
    income, expense = repo.total(month, Kind.income), repo.total(month, Kind.expense)
    return MonthFlow(
        month=month,
        income_cents=income,
        expense_cents=expense,
        saved_percent=round((income - expense) * 100 / income) if income else None,
    )


def complete_months(ctx: Context, before: str | None = None) -> list[str]:
    """Os últimos meses que ensinam o normal, do mais novo para o mais antigo. O corrente ainda não
    terminou, e o primeiro só vale se foi anotado desde o começo: puxariam a média para baixo.
    `before`: os que vieram antes desse mês, em vez do corrente."""
    money, now = TransactionRepository(ctx.db), before or month_of(ctx.today)
    first = money.first_day()
    if first is None:
        return []
    begin = month_of(first) if first.day <= FIRST_DAYS else shift(month_of(first), 1)
    recent = [shift(now, -i) for i in range(1, AVERAGE_OF + 1)]
    return [m for m in recent if m >= begin and money.total(m, Kind.expense)]


def freedom(ctx: Context) -> Freedom:
    repo = PlanningRepository(ctx.db)
    reserve = repo.reserve()
    goal_months, informed = repo.settings()
    complete = [flow(ctx, month) for month in complete_months(ctx)]
    average = round(sum(f.expense_cents for f in complete) / len(complete)) if complete else None
    cost = informed or average
    with_income = [f for f in complete if f.income_cents]
    saving = (
        round(sum(f.income_cents - f.expense_cents for f in with_income) / len(with_income))
        if with_income
        else None
    )
    to_goal = None
    if reserve and goal_months and cost and saving and saving > 0:
        to_goal = max(0, math.ceil((goal_months * cost - reserve[1]) / saving))
    return Freedom(
        reserve_cents=reserve[1] if reserve else None,
        reserve_date=reserve[0] if reserve else None,
        goal_months=goal_months,
        cost_cents=cost,
        cost_informed=informed is not None,
        cost_months=len(complete),
        # Para baixo: melhor contar com menos do que com mais.
        months=math.floor(reserve[1] / cost * 10) / 10 if reserve and cost else None,
        monthly_saving_cents=saving,
        months_to_goal=to_goal,
    )


def overview(ctx: Context, month: str) -> Overview:
    money = TransactionRepository(ctx.db)
    spent = {c.category: c.total_cents for c in money.expenses_by_category(month)}
    before = shift(month, -1)
    same_day = day_in(before, ctx.today.day if month == month_of(ctx.today) else 31)
    bills = bills_in(ctx, month)
    pending = [bill for bill in bills if bill.paid_cents is None]
    return Overview(
        month=month,
        expense_cents=money.total(month, Kind.expense),
        before_cents=sum(
            t.amount_cents
            for t in money.list_month(before)
            if t.kind is Kind.expense and t.date <= same_day
        ),
        open_expense_cents=sum(b.amount_cents for b in pending if b.kind is Kind.expense),
        open_income_cents=sum(b.amount_cents for b in pending if b.kind is Kind.income),
        budgets=[
            Budget(category=category, limit_cents=limit, spent_cents=spent.get(category, 0))
            for category, limit in PlanningRepository(ctx.db).budgets().items()
        ],
        bills=bills,
        months=[flow(ctx, shift(month, i)) for i in range(1 - SHOWN_MONTHS, 1)],
        freedom=freedom(ctx),
    )
