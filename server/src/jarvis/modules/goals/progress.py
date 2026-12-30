"""Quanto falta para uma meta, sempre a partir do que já está guardado no Jarvis.

A previsão é só uma conta reta: o ritmo dos últimos dias, repetido. Com poucos dias, ela não sai.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

from jarvis.core.module import Context
from jarvis.core.text import hours
from jarvis.modules.finance.money import format_brl
from jarvis.modules.goals.models import Follows, Measure
from jarvis.modules.goals.repository import EntryRow, GoalRow
from jarvis.modules.investments.models import Investment
from jarvis.modules.investments.module import InvestmentsModule, first_day, grown_between, values_on
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.routine.models import Habit, Unit
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.tasks.models import Task

WINDOW = 90  # dias que contam para o ritmo
SHORTEST = 14  # com menos dias que isso, qualquer previsão seria chute
FARTHEST = 3650
MONTH = 30.44
POINTS = 26  # no gráfico de uma meta
SOON = 45  # com menos dias até o prazo, "por mês" já não diz nada


@dataclass(frozen=True)
class Reading:
    """O que se sabe de uma meta hoje."""

    current: int | None
    source: str
    start: int = 0  # de onde ela partiu; só muda a conta quando a meta é diminuir
    estimated: bool = False
    first: date | None = None  # o primeiro dia com valor conhecido
    grown: int = 0  # quanto mudou de `since` até hoje
    since: date | None = None


def value_on(entries: Sequence[EntryRow], day: date) -> int | None:
    """O último total dito até o dia, mais o que somou depois dele."""
    value: int | None = None
    for entry in entries:
        if entry.date > day:
            break
        value = entry.total if entry.total is not None else (value or 0) + (entry.added or 0)
    return value


def _since(first: date | None, today: date) -> date | None:
    if first is None:
        return None
    since = max(first, today - timedelta(days=WINDOW))
    return since if (today - since).days >= SHORTEST else None


def _noted(entries: Sequence[EntryRow], today: date) -> Reading:
    current = value_on(entries, today)
    first = entries[0].date if entries else None
    since = _since(first, today)
    grown = (current or 0) - (value_on(entries, since) or 0) if since else 0
    start = (value_on(entries, first) or 0) if first else 0
    return Reading(current, "o que você anota aqui", start, False, first, grown, since)


def _reserve(ctx: Context) -> Reading:
    known = [(day, cents) for day, cents in PlanningRepository(ctx.db).reserves()]
    source = "a sua reserva"
    if not known:
        return Reading(None, source)
    since = _since(known[0][0], ctx.today)
    before = [cents for day, cents in known if since and day <= since]
    grown = known[-1][1] - before[-1] if before else 0
    return Reading(known[-1][1], source, first=known[0][0], grown=grown, since=since)


def _invested(ctx: Context, investment_id: int | None) -> Reading:
    items: list[Investment] = InvestmentsModule().portfolio(ctx).investments
    if investment_id is not None:
        items = [item for item in items if item.id == investment_id]
    if not items:
        gone = "um investimento que foi apagado" if investment_id else "os seus investimentos"
        return Reading(None, gone)
    first = first_day(ctx, investment_id)
    since = _since(first, ctx.today)
    grown = grown_between(ctx, since, ctx.today, investment_id) if since else 0
    return Reading(
        sum(item.value_cents for item in items),
        items[0].name if investment_id else "os seus investimentos",
        estimated=any(item.estimated for item in items),
        first=first,
        grown=grown,
        since=since,
    )


def habit_of(ctx: Context, goal: GoalRow) -> Habit | None:
    return RoutineRepository(ctx.db).any_habit(goal.habit_id) if goal.habit_id else None


def _habit(ctx: Context, goal: GoalRow, habit: Habit) -> Reading:
    repo = RoutineRepository(ctx.db)

    def done(start: date) -> int:
        days, amount = repo.total_between(habit.id, start, ctx.today)
        return days if habit.unit is Unit.check else amount

    since = _since(goal.started, ctx.today)
    return Reading(
        done(goal.started),
        f"o que você registra em {habit.name}",
        first=goal.started,
        grown=done(since) if since else 0,
        since=since,
    )


def read(
    ctx: Context, goal: GoalRow, entries: Sequence[EntryRow], steps: Sequence[Task]
) -> Reading:
    match goal.measure:
        case Measure.steps:
            done = sum(step.done for step in steps)
            return Reading(done if steps else None, "os passos feitos")
        case Measure.habit:
            habit = habit_of(ctx, goal)
            return _habit(ctx, goal, habit) if habit else Reading(None, "um hábito que saiu")
        case Measure.money if goal.follows is Follows.reserve:
            return _reserve(ctx)
        case Measure.money if goal.follows is Follows.invested:
            return _invested(ctx, goal.investment_id)
        case _:
            return _noted(entries, ctx.today)


def _days(first: date, today: date) -> list[date]:
    """De `first` até hoje, em no máximo `POINTS` passos iguais."""
    step = max(1, ceil((today - first).days / POINTS))
    return [today - timedelta(days=n) for n in range(0, (today - first).days + 1, step)][::-1]


def history(
    ctx: Context, goal: GoalRow, entries: Sequence[EntryRow], steps: Sequence[Task]
) -> list[tuple[date, int | None, bool]]:
    """(dia, valor, se tem estimativa), de quando há o primeiro valor até hoje."""
    if goal.measure is Measure.steps:
        done = sorted(s.done_at.astimezone(ctx.tz).date() for s in steps if s.done_at)
        first = done[0] if done else ctx.today
        return [(d, sum(day <= d for day in done), False) for d in _days(first, ctx.today)]
    first = read(ctx, goal, entries, steps).first
    if first is None:
        return []
    days = _days(first, ctx.today)
    if goal.measure is Measure.habit and (habit := habit_of(ctx, goal)):
        repo = RoutineRepository(ctx.db)
        pairs = [repo.total_between(habit.id, goal.started, day) for day in days]
        at = 0 if habit.unit is Unit.check else 1
        return [(day, pair[at], False) for day, pair in zip(days, pairs, strict=True)]
    if goal.follows is Follows.invested:
        totals = values_on(ctx, days, goal.investment_id)
        return [(d, t.cents, t.estimated) for d, t in zip(days, totals, strict=True)]
    if goal.follows is Follows.reserve:
        known = PlanningRepository(ctx.db).reserves()
        return [(d, [cents for day, cents in known if day <= d][-1], False) for d in days]
    return [(day, value_on(entries, day), False) for day in days]


def shrinking(goal: GoalRow, target: int, start: int) -> bool:
    """Só um número pode ser para diminuir: o peso, o tempo de uma corrida."""
    return goal.measure is Measure.number and start > target


def percent(current: int, target: int, start: int, down: bool) -> int:
    done, whole = (start - current, start - target) if down else (current, target)
    return max(0, min(100, done * 100 // whole)) if whole else 100


def left(current: int, target: int, down: bool) -> int:
    return max(0, current - target if down else target - current)


def forecast(reading: Reading, remaining: int, down: bool, today: date) -> date | None:
    """PROJEÇÃO: o dia em que chega, se o ritmo continuar igual. None = não dá para dizer."""
    if reading.since is None or remaining <= 0:
        return None
    grown = -reading.grown if down else reading.grown
    if grown <= 0:
        return None
    days = ceil(remaining * (today - reading.since).days / grown)
    return today + timedelta(days=days) if days <= FARTHEST else None


def needed(remaining: int, due: date | None, today: date) -> int | None:
    """Quanto por mês para chegar no prazo."""
    if due is None or remaining <= 0 or (due - today).days < SOON:
        return None
    return ceil(remaining / ((due - today).days / MONTH))


def show(goal: GoalRow, value: int, habit: Habit | None = None) -> str:
    """O valor com a unidade certa: "R$ 1.200,00", "78,5 kg", "12h30", "8 vezes"."""
    if goal.measure is Measure.money:
        return format_brl(value)
    if goal.measure is Measure.number:
        whole, cents = divmod(value, 100)
        text = f"{whole:,}".replace(",", ".") + (f",{cents:02}".rstrip("0") if cents else "")
        return f"{text} {goal.unit}" if goal.unit else text
    if goal.measure is Measure.steps:
        return f"{value} passo{'' if value == 1 else 's'}"
    if habit and habit.unit is Unit.minutes:
        return hours(value)
    noun = "página" if habit and habit.unit is Unit.pages else "vez"
    plural = "páginas" if noun == "página" else "vezes"
    return f"{value} {noun if value == 1 else plural}"
