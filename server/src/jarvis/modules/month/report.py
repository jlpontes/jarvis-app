"""As contas do fechamento do mês, tiradas do que os outros módulos já guardam."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from jarvis.core.module import Context
from jarvis.modules.cards.analysis import ABOVE_USUAL
from jarvis.modules.cards.sorting import FEES_CATEGORY
from jarvis.modules.finance.models import DEFAULT_CATEGORY, Kind
from jarvis.modules.finance.places import merchant_of, place_key
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.investments.module import moved_between
from jarvis.modules.learning.repository import LearningRepository
from jarvis.modules.month.models import (
    CategoryChange,
    HabitMonth,
    LimitIdea,
    MonthReport,
    PlaceTotal,
)
from jarvis.modules.planning.plan import bills_in, complete_months, day_in, flow, month_of, shift
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.review.repository import ReviewRepository
from jarvis.modules.routine.plan import KEPT, Planner
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.tasks.repository import TaskRepository
from jarvis.modules.training.repository import TrainingRepository

SHOWN_PLACES = 5
WORTH = 50_00  # menos que isso acima do normal não merece conversa
IDEAS = 2
ROUND = 10_00  # um limite é um número redondo


def _places(ctx: Context, month: str) -> list[PlaceTotal]:
    """Onde o dinheiro mais foi. Aluguel e luz ficam de fora: todo mês ganhariam."""
    fixed = {bill.transaction_id for bill in bills_in(ctx, month)}
    planning = PlanningRepository(ctx.db)
    fixed |= planning.linked()
    names = {place_key(bill.name) for bill in planning.bills()}  # de antes do cadastro também
    found: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for item in TransactionRepository(ctx.db).list_month(month):
        key = place_key(item.description)
        if item.kind is Kind.expense and item.id not in fixed and key not in names:
            found[key].append((merchant_of(item.description)[1], item.amount_cents))
    totals = [
        PlaceTotal(name=group[0][0], total_cents=sum(c for _, c in group), count=len(group))
        for group in found.values()
    ]
    return sorted(totals, key=lambda p: (-p.total_cents, p.name))[:SHOWN_PLACES]


def _habits(ctx: Context, first: date, last: date, before: date) -> list[HabitMonth]:
    repo = RoutineRepository(ctx.db)
    planner = Planner(repo, before, last)
    had = {c.habit_id for c in repo.checkins(before, first - timedelta(days=1))}

    def kept(habit_id: int, start: date, end: date) -> int:
        days = (start + timedelta(days=i) for i in range((end - start).days + 1))
        return sum(planner.level(day, habit_id) in KEPT for day in days)

    habits = [
        HabitMonth(
            name=habit.name,
            days=kept(habit.id, first, last),
            before=kept(habit.id, before, first - timedelta(days=1)) if had else None,
        )
        for habit in planner.habits.values()
    ]
    return sorted((h for h in habits if h.days or h.before), key=lambda h: -h.days)


def _ideas(categories: list[CategoryChange], limited: set[str]) -> list[LimitIdea]:
    """Um limite para o que passou bem do normal e ainda não tem um: o próprio normal."""
    above = [
        LimitIdea(
            category=c.category,
            total_cents=c.total_cents,
            usual_cents=c.usual_cents,
            limit_cents=-(-c.usual_cents // ROUND) * ROUND,
        )
        for c in categories
        if c.usual_cents
        and c.category not in {*limited, FEES_CATEGORY, DEFAULT_CATEGORY}
        and c.total_cents >= c.usual_cents * ABOVE_USUAL
        and c.total_cents - c.usual_cents >= WORTH
    ]
    return sorted(above, key=lambda i: i.usual_cents - i.total_cents)[:IDEAS]


def month_report(ctx: Context, month: str) -> MonthReport:
    money, planning = TransactionRepository(ctx.db), PlanningRepository(ctx.db)
    partial = month == month_of(ctx.today)
    first, last = day_in(month, 1), min(day_in(month, 31), ctx.today)
    previous = day_in(shift(month, -1), 1)

    spent = {c.category: c.total_cents for c in money.expenses_by_category(month)}
    past = [] if partial else complete_months(ctx, month)
    before = [{c.category: c.total_cents for c in money.expenses_by_category(m)} for m in past]

    def usual(category: str) -> int | None:
        # Um mês só não diz o que é normal.
        many = len(before) > 1
        return round(sum(b.get(category, 0) for b in before) / len(before)) if many else None

    categories = [
        CategoryChange(category=c, total_cents=total, usual_cents=usual(c))
        for c, total in spent.items()
    ]
    limits = planning.budgets()
    totals = flow(ctx, month)
    midnight = datetime.combine(first, time.min, ctx.tz)
    after = datetime.combine(last + timedelta(days=1), time.min, ctx.tz)
    routine = RoutineRepository(ctx.db)
    invested, company, earned = moved_between(ctx, first, last)
    report = MonthReport(
        month=month,
        partial=partial,
        income_cents=totals.income_cents,
        expense_cents=totals.expense_cents,
        saved_percent=totals.saved_percent,
        usual_expense_cents=(
            round(sum(sum(b.values()) for b in before) / len(before)) if len(before) > 1 else None
        ),
        usual_months=len(before),
        categories=categories,
        places=_places(ctx, month),
        fees_cents=spent.get(FEES_CATEGORY, 0),
        kept_limits=sum(spent.get(category, 0) <= limit for category, limit in limits.items()),
        limits=len(limits),
        invested_cents=invested,
        company_cents=company,
        earned_cents=earned,
        habits=_habits(ctx, first, last, previous),
        north_minutes=routine.north_minutes(first, last),
        north_before=routine.north_minutes(previous, first - timedelta(days=1)),
        workouts=len(TrainingRepository(ctx.db).between(first, last)),
        tasks_done=TaskRepository(ctx.db).done_between(midnight, after),
        learnings=len(LearningRepository(ctx.db).between(first, last)),
        diary_days=len(ReviewRepository(ctx.db).notes(first, last)),
        ideas=_ideas(categories, set(limits)),
        empty=False,
    )
    lived = (
        *(report.income_cents, report.expense_cents, report.invested_cents, report.earned_cents),
        *(report.workouts, report.tasks_done, report.learnings, report.diary_days),
        *(h.days for h in report.habits),
    )
    return report.model_copy(update={"empty": not any(lived)})
