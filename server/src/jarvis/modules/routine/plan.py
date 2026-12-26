"""As contas da rotina: que modo vale em cada dia, o que ele pede e quanto já foi feito.

Consistência sem punição: fazer o mínimo do modo mantém o hábito, a meta da semana cumprida vira
bônus, e nada aqui conta falhas nem sequência quebrada.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta

from jarvis.core.errors import JarvisError
from jarvis.core.holidays import holiday
from jarvis.core.module import Context
from jarvis.core.text import plain
from jarvis.modules.agenda.module import all_events
from jarvis.modules.routine.models import (
    DayDot,
    DayItem,
    DayPlan,
    Habit,
    HabitWeek,
    Level,
    Mode,
    ModeItem,
    ModeSource,
    North,
    Rule,
    Unit,
    Week,
)
from jarvis.modules.routine.repository import Checkin, RoutineRepository

KEPT = (Level.kept, Level.full)


def level_of(amount: int, target: int | None, minimum: int | None) -> Level:
    if amount <= 0:
        return Level.none
    if target is None or amount >= target:  # sem meta no dia, qualquer coisa é bônus
        return Level.full
    if minimum is None or amount >= minimum:
        return Level.kept
    return Level.started


def _checkin_level(checkin: Checkin | None) -> Level:
    if checkin is None:
        return Level.none
    return level_of(checkin.amount, checkin.target, checkin.min_target)


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def rule_for(day: date, rules: Iterable[Rule]) -> Rule | None:
    """A regra de período mais curto ganha (semestre vence "sempre"); no empate, a mais nova."""
    valid = [
        r
        for r in rules
        if day.weekday() in r.weekdays
        and (r.start_date is None or r.end_date is None or r.start_date <= day <= r.end_date)
    ]

    def span(rule: Rule) -> tuple[int, int]:
        if rule.start_date is None or rule.end_date is None:
            return date.max.toordinal(), -rule.id
        return (rule.end_date - rule.start_date).days, -rule.id

    return min(valid, key=span, default=None)


class Planner:
    """A rotina entre dois dias, lida do banco uma vez só."""

    def __init__(self, repo: RoutineRepository, start: date, end: date) -> None:
        self._modes = {m.id: m for m in repo.modes()}
        self._default = next(m for m in self._modes.values() if m.is_default)
        self._rules = repo.rules()
        self._chosen = repo.chosen(start, end)
        self._holiday_mode = repo.holiday_mode()
        self._by_agenda: dict[date, tuple[int, str]] = {}
        if links := {plain(link.name): link.mode_id for link in repo.links()}:
            for event in all_events(repo.db, start, end):
                if not event.skipped and (mode_id := links.get(plain(event.title))):
                    self._by_agenda.setdefault(event.date, (mode_id, event.title))
        self.habits: dict[int, Habit] = {h.id: h for h in repo.habits()}
        self._checkins: dict[date, dict[int, Checkin]] = defaultdict(dict)
        for checkin in repo.checkins(monday_of(start), end):
            self._checkins[checkin.date][checkin.habit_id] = checkin

    def mode_on(self, day: date) -> tuple[Mode, ModeSource, str | None]:
        if day in self._chosen:
            return self._modes[self._chosen[day]], ModeSource.chosen, None
        if self._holiday_mode and (name := holiday(day)):
            return self._modes[self._holiday_mode], ModeSource.agenda, name
        if day in self._by_agenda:
            mode_id, title = self._by_agenda[day]
            return self._modes[mode_id], ModeSource.agenda, title
        if rule := rule_for(day, self._rules):
            return self._modes[rule.mode_id], ModeSource.rule, rule.label
        return self._default, ModeSource.default, None

    def goal(self, day: date, habit_id: int) -> tuple[int | None, int | None]:
        """(meta, mínimo) do hábito nesse dia, ou (None, None) se o modo não pede."""
        for item in self.mode_on(day)[0].items:
            if item.habit_id == habit_id:
                return item.target, item.min_target
        return None, None

    def amount(self, day: date, habit_id: int) -> int:
        checkin = self._checkins[day].get(habit_id)
        return checkin.amount if checkin else 0

    def level(self, day: date, habit_id: int) -> Level:
        return _checkin_level(self._checkins[day].get(habit_id))

    def _kept_before(self, day: date, habit_id: int) -> int:
        monday = monday_of(day)
        days = (monday + timedelta(days=i) for i in range((day - monday).days))
        return sum(self.level(d, habit_id) in KEPT for d in days)

    def _item(self, day: date, item: ModeItem) -> DayItem:
        habit = self.habits.get(item.habit_id) if item.habit_id is not None else None
        if habit is None:
            return DayItem(
                **item.model_dump(),
                unit=None,
                north=False,
                amount=0,
                level=Level.none,
                weekly_target=None,
                week_count=0,
                optional=False,
            )
        level = self.level(day, habit.id)
        before = self._kept_before(day, habit.id)
        done = level in KEPT
        return DayItem(
            **item.model_copy(update={"note": item.note or habit.note}).model_dump(),
            unit=habit.unit,
            north=habit.north,
            amount=self.amount(day, habit.id),
            level=level,
            weekly_target=habit.weekly_target,
            week_count=before + done,
            optional=not done and habit.weekly_target is not None and before >= habit.weekly_target,
        )

    def day(self, day: date) -> DayPlan:
        mode, source, label = self.mode_on(day)
        items = [self._item(day, item) for item in mode.items]
        planned = {item.habit_id for item in mode.items}
        # O que foi feito fora do plano também conta e aparece.
        for habit_id in self._checkins[day]:
            if habit_id not in planned and (habit := self.habits.get(habit_id)):
                extra = ModeItem(
                    habit_id=habit_id,
                    title=habit.name,
                    note=None,
                    start_time=None,
                    end_time=None,
                    target=None,
                    min_target=None,
                )
                items.append(self._item(day, extra))
        habits = [item for item in items if item.habit_id is not None]
        kept = sum(item.level in KEPT for item in habits)
        left = sum(item.level not in KEPT and not item.optional for item in habits)
        return DayPlan(
            date=day,
            mode_id=mode.id,
            mode_name=mode.name,
            mode_source=source,
            mode_label=label,
            items=items,
            kept=kept,
            expected=kept + left,
        )


def day_plan(ctx: Context, day: date) -> DayPlan:
    return Planner(RoutineRepository(ctx.db), day, day).day(day)


def week(ctx: Context, day: date) -> Week:
    repo = RoutineRepository(ctx.db)
    start = monday_of(day)
    days = [start + timedelta(days=i) for i in range(7)]
    planner = Planner(repo, days[0], days[-1])
    habits: list[HabitWeek] = []
    for habit in planner.habits.values():
        levels = [planner.level(d, habit.id) for d in days]
        habits.append(
            HabitWeek(
                habit_id=habit.id,
                name=habit.name,
                weekly_target=habit.weekly_target,
                count=sum(level in KEPT for level in levels),
                levels=levels,
            )
        )
    first = day.replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    return Week(
        start=start,
        days=[DayDot(**planner.day(d).model_dump(include=set(DayDot.model_fields))) for d in days],
        habits=habits,
        north=North(
            text=repo.north(),
            week_minutes=repo.north_minutes(days[0], days[-1]),
            month_minutes=repo.north_minutes(first, next_month - timedelta(days=1)),
            total_minutes=repo.north_minutes(date.min, date.max),
        ),
    )


ASKED, USUAL = 7, 5  # das últimas 7 vezes que o modo pediu, em pelo menos 5 foi feito


def usual_habits(ctx: Context, day: date) -> list[int]:
    """Hábitos de feito ou não feito que a pessoa quase sempre faz. Só serve para sugerir."""
    planner = Planner(RoutineRepository(ctx.db), day - timedelta(days=28), day - timedelta(days=1))
    asked: dict[int, list[bool]] = defaultdict(list)
    for back in range(1, 29):
        before = day - timedelta(days=back)
        for item in planner.mode_on(before)[0].items:
            habit = planner.habits.get(item.habit_id) if item.habit_id is not None else None
            if habit and habit.unit is Unit.check and len(asked[habit.id]) < ASKED:
                asked[habit.id].append(planner.level(before, habit.id) in KEPT)
    return [habit_id for habit_id, kept in asked.items() if sum(kept) >= USUAL]


def complete_habits(ctx: Context, habit_ids: Iterable[int], day: date) -> list[str]:
    """Registra a meta do dia em cada hábito, sem diminuir o que já havia. Devolve os nomes."""
    repo = RoutineRepository(ctx.db)
    planner = Planner(repo, day, day)
    names: list[str] = []
    for habit_id in dict.fromkeys(habit_ids):
        habit = planner.habits.get(habit_id)
        target, minimum = planner.goal(day, habit_id)
        if habit is None or target is None:
            raise JarvisError("Um dos hábitos não faz parte do dia. Abra a tela de novo.")
        amount = max(target, planner.amount(day, habit_id))
        repo.put_checkin(Checkin(habit_id, day, amount, target, minimum), ctx.now)
        names.append(habit.name)
    return names
