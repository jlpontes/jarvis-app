"""As contas do planejamento. O que é previsto ou projetado nunca se mistura com o que aconteceu."""

import math
from calendar import monthrange
from datetime import date, timedelta

from jarvis.core.module import Context
from jarvis.core.text import plain
from jarvis.modules.finance.models import Kind
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.planning.models import Bill, Budget, Freedom, MonthFlow, Overview
from jarvis.modules.planning.repository import PlanningRepository

AVERAGE_OF = 3  # meses completos na média do custo de vida
SHOWN_MONTHS = 6
# Uma conta aparece em Hoje um pouco antes de vencer e não some logo depois.
SOON = timedelta(days=3)
LATE = timedelta(days=15)


def month_of(day: date) -> str:
    return f"{day:%Y-%m}"


def shift(month: str, count: int) -> str:
    index = int(month[:4]) * 12 + int(month[5:]) - 1 + count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def day_in(month: str, day: int) -> date:
    """O dia 31 vira o último dia nos meses mais curtos."""
    year, number = int(month[:4]), int(month[5:])
    return date(year, number, min(day, monthrange(year, number)[1]))


def bills_in(ctx: Context, month: str) -> list[Bill]:
    """As contas do mês. Um lançamento solto com o mesmo nome também conta como pagamento."""
    repo = PlanningRepository(ctx.db)
    paid, linked = repo.paid(month), repo.linked()
    loose = {
        (plain(t.description), t.kind): t.amount_cents
        for t in TransactionRepository(ctx.db).list_month(month)
        if t.id not in linked
    }
    result: list[Bill] = []
    for row in repo.bills():
        if month < row.first_month and row.id not in paid:
            continue
        linked_cents = paid[row.id][1] if row.id in paid else None
        result.append(
            Bill(
                id=row.id,
                name=row.name,
                kind=row.kind,
                amount_cents=row.amount_cents,
                category=row.category,
                day=row.day,
                month=month,
                due_date=day_in(month, row.day),
                paid_cents=linked_cents or loose.get((plain(row.name), row.kind)),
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


def freedom(ctx: Context) -> Freedom:
    repo = PlanningRepository(ctx.db)
    reserve = repo.reserve()
    goal_months, informed = repo.settings()
    now = month_of(ctx.today)
    # Só meses completos: o mês corrente ainda não terminou e puxaria a média para baixo.
    recent = [flow(ctx, shift(now, -i)) for i in range(1, AVERAGE_OF + 1)]
    complete = [f for f in recent if f.expense_cents]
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
