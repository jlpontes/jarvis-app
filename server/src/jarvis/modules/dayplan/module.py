"""Módulo "plano": encaixa o que falta fazer nas horas livres do dia.

Não grava nada. A pessoa vê a proposta e, se quiser, marca a hora de uma tarefa.
"""

from dataclasses import dataclass
from datetime import date

from jarvis.core.command import Response
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import WEEKDAYS, plain
from jarvis.modules.agenda.module import events_between
from jarvis.modules.dayplan.models import DayProposal, PlanArgs, Slot, SlotKind
from jarvis.modules.focus.repository import FocusRepository
from jarvis.modules.routine.models import DayItem, Unit
from jarvis.modules.routine.plan import KEPT, day_plan, level_of
from jarvis.modules.tasks.models import Priority, Task, TaskFilter
from jarvis.modules.tasks.repository import TaskRepository
from jarvis.modules.training.module import next_workout

# Em minutos desde a meia-noite.
MORNING, NIGHT = 8 * 60, 22 * 60
MIDNIGHT = 24 * 60
EARLY = "04:00"  # antes disso ainda é a noite de ontem
EVENING = "18:00"
EVENT_LENGTH = 60  # compromisso sem hora de fim
ITEM_LENGTH = 30  # horário da rotina sem fim, como "Acordar"
TASK_LENGTH = 30
SHORTEST = 10
PAUSE = 10  # entre uma coisa e outra
MOST_TASKS = 6  # mais que isso num dia não é plano, é lista


@dataclass(frozen=True)
class _Wish:
    title: str
    kind: SlotKind
    id: int
    length: int
    least: int  # se não couber inteiro
    note: str | None = None


def _minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:])


def _clock(minutes: int) -> str:
    return "23:59" if minutes >= MIDNIGHT else f"{minutes // 60:02}:{minutes % 60:02}"


def _slot(
    start: str, end: str | None, length: int, title: str, kind: SlotKind, **more: str | int | None
) -> Slot:
    first = _minutes(start)
    last = _minutes(end) if end else first + length
    if last <= first:  # atravessa a meia-noite
        last = MIDNIGHT
    note, item_id = more.get("note"), more.get("id")
    return Slot(
        start=start,
        end=_clock(last),
        title=title,
        note=str(note) if note else None,
        kind=kind,
        id=int(item_id) if item_id else None,
        proposed=False,
    )


def _bedtime(items: list[DayItem]) -> int | None:
    """A hora de "Dormir" na rotina, se for antes da meia-noite: nada se encaixa depois."""
    return min(
        (
            _minutes(i.start_time)
            for i in items
            if i.habit_id is None
            and i.start_time
            and i.start_time >= EVENING
            and plain(i.title).startswith("dormir")
        ),
        default=None,
    )


def _in_focus(ctx: Context, items: list[DayItem]) -> tuple[list[DayItem], list[Slot]]:
    """O foco em andamento ocupa a agenda até acabar, e já conta para o hábito dele."""
    focus = FocusRepository(ctx.db).running()
    if focus is None or focus.ends_at <= ctx.now:
        return items, []
    start, end = (t.astimezone(ctx.tz) for t in (focus.started_at, focus.ends_at))
    if start.date() != ctx.today:
        return items, []
    slot = _slot(f"{start:%H:%M}", f"{end:%H:%M}", 0, focus.title, SlotKind.routine, note="em foco")
    counted: list[DayItem] = []
    for item in items:
        if item.habit_id is not None and item.habit_id == focus.habit_id:
            amount = item.amount + focus.minutes
            level = level_of(amount, item.target, item.min_target)
            item = item.model_copy(update={"amount": amount, "level": level})
        counted.append(item)
    return counted, [slot]


def _fixed(ctx: Context, items: list[DayItem], tasks: list[Task], args: PlanArgs) -> list[Slot]:
    """O que já tem hora."""
    day = args.date or ctx.today
    slots = [
        _slot(e.start_time, e.end_time, EVENT_LENGTH, e.title, SlotKind.event, note=e.place)
        for e in events_between(ctx, day, day)
        if e.start_time
    ]
    starts = {s.start for s in slots}
    for item in items:
        # "Aula, 19:00" na rotina e "Cálculo, 19:00" na agenda são a mesma coisa.
        same = item.habit_id is None and item.start_time in starts
        # "Dormir, 00:30" é o fim deste dia, e não o começo: ali o plano já acabou.
        bedtime = item.habit_id is None and plain(item.title).startswith("dormir")
        if bedtime and (item.start_time or "") < EARLY:
            continue
        if item.start_time and not same and item.level not in KEPT:
            kind = SlotKind.habit if item.habit_id else SlotKind.routine
            slots.append(
                _slot(
                    item.start_time,
                    item.end_time,
                    ITEM_LENGTH,
                    item.title,
                    kind,
                    note=item.note,
                    id=item.habit_id,
                )
            )
    slots += [
        _slot(t.due_time, None, TASK_LENGTH, t.title, SlotKind.task, id=t.id)
        for t in tasks
        if t.due_time and t.due_date == day
    ]
    return slots


def _wishes(
    ctx: Context,
    items: list[DayItem],
    loose: list[Task],
    marked: set[str],
    passed: dict[int, int],
) -> list[_Wish]:
    """O que falta e não tem hora, na ordem em que vale encaixar. `marked`: já está na agenda.
    `passed`: os hábitos cuja hora passou, com os minutos que ocupavam."""
    workout = next_workout(ctx)
    habits: list[tuple[bool, _Wish]] = []
    for item in items:
        if item.habit_id is None or item.start_time or item.optional or item.level in KEPT:
            continue
        if plain(item.title) in marked:
            continue
        if item.unit is Unit.minutes and item.target:
            length = max(SHORTEST, item.target - item.amount)
            least = max(SHORTEST, (item.min_target or item.target) - item.amount)
        elif item.habit_id in passed:
            length = least = passed[item.habit_id]
        else:
            continue
        note = workout[1] if workout and workout[0] == item.habit_id else None
        habits.append(
            (item.north, _Wish(item.title, SlotKind.habit, item.habit_id, length, least, note))
        )
    wishes = [
        (t.priority is Priority.high, _Wish(t.title, SlotKind.task, t.id, TASK_LENGTH, TASK_LENGTH))
        for t in loose
    ]
    return [
        *(w for urgent, w in wishes if urgent),
        *(w for _, w in sorted(habits, key=lambda h: not h[0])),
        *(w for urgent, w in wishes if not urgent),
    ]


def _windows(slots: list[Slot], start: int, end: int) -> list[list[int]]:
    """As horas livres, como [começo, fim]."""
    free: list[list[int]] = []
    at = start
    for slot in sorted(slots, key=lambda s: s.start):
        first, last = _minutes(slot.start), _minutes(slot.end)
        if first > at:
            free.append([at, min(first, end)])
        at = max(at, last)
    if at < end:
        free.append([at, end])
    return [w for w in free if w[1] - w[0] >= SHORTEST]


def free_time(ctx: Context, day: date, start: int, length: int) -> int | None:
    """A primeira hora livre do dia, depois de `start`, em que cabem `length` minutos."""
    tasks = [t for t in TaskRepository(ctx.db).list(TaskFilter.pending, day) if t.due_date == day]
    items = day_plan(ctx, day).items
    slots = [
        # Outra tarefa marcada pode ser um bloco como este: conta o mesmo tamanho.
        s.model_copy(update={"end": _clock(_minutes(s.start) + length)})
        if s.kind is SlotKind.task
        else s
        for s in _fixed(ctx, items, tasks, PlanArgs(date=day))
    ]
    windows = _windows(slots, start, min(NIGHT, _bedtime(items) or NIGHT))
    return next((_round_up(a) for a, b in windows if b - _round_up(a) >= length), None)


def _spot(windows: list[list[int]], wish: _Wish) -> list[int] | None:
    """A primeira janela em que cabe inteiro; senão a maior, se der ao menos o mínimo."""
    whole = next((w for w in windows if w[1] - w[0] >= wish.length), None)
    if whole is not None:
        return whole
    largest = max(windows, key=lambda w: w[1] - w[0], default=None)
    return largest if largest and largest[1] - largest[0] >= wish.least else None


def _round_up(minutes: int) -> int:
    return -(-minutes // 5) * 5


def propose(ctx: Context, args: PlanArgs) -> DayProposal:
    day = args.date or ctx.today
    if day < ctx.today:
        raise JarvisError("Esse dia já passou.")
    items, focus = day_plan(ctx, day).items, list[Slot]()
    if day == ctx.today:
        items, focus = _in_focus(ctx, items)
    tasks = TaskRepository(ctx.db).list(TaskFilter.today, day)
    if day != ctx.today:  # o que é de hoje ainda pode ser feito hoje
        tasks = [t for t in tasks if t.due_date == day]
    slots = _fixed(ctx, items, tasks, args) + focus
    timed = {s.id for s in slots if s.kind is SlotKind.task}

    routine = [_minutes(i.start_time) for i in items if i.start_time and i.start_time >= EARLY]
    start, end = min([MORNING, *routine]), _bedtime(items) or max([NIGHT, *routine])
    passed: dict[int, int] = {}
    if day == ctx.today:
        now = ctx.local_now.hour * 60 + ctx.local_now.minute
        start = max(start, _round_up(now))
        # O que tinha hora e não foi feito também procura um lugar novo.
        passed = {
            s.id: _minutes(s.end) - _minutes(s.start)
            for s in slots
            if s.id and s.kind is SlotKind.habit and _minutes(s.end) <= now
        }
        items = [
            i.model_copy(update={"start_time": None}) if i.habit_id in passed else i for i in items
        ]
        slots = [s for s in slots if _minutes(s.end) > now]
        timed &= {s.id for s in slots if s.kind is SlotKind.task}
    loose = [t for t in tasks if t.id not in timed]
    marked = {plain(e.title) for e in events_between(ctx, day, day) if e.start_time}
    windows = _windows(slots, start, end)
    left: list[str] = []
    placed_tasks = 0
    for wish in _wishes(ctx, items, loose, marked, passed):
        too_many = wish.kind is SlotKind.task and placed_tasks >= MOST_TASKS
        spot = None if too_many else _spot(windows, wish)
        if spot is None:
            left.append(wish.title)
            continue
        placed_tasks += wish.kind is SlotKind.task
        length = min(wish.length, (spot[1] - spot[0]) // 5 * 5)
        note = wish.note
        if length < wish.length:
            note = " · ".join(filter(None, [note, f"{length} de {wish.length} min"]))
        slots.append(
            Slot(
                start=_clock(spot[0]),
                end=_clock(spot[0] + length),
                title=wish.title,
                note=note,
                kind=wish.kind,
                id=wish.id,
                proposed=True,
            )
        )
        spot[0] += length + PAUSE
    return DayProposal(date=day, slots=sorted(slots, key=lambda s: s.start), left=left)


def _text(data: DayProposal, today: bool) -> str:
    name = "hoje" if today else f"{WEEKDAYS[data.date.weekday()]}, {data.date:%d/%m}"
    if not data.slots and not data.left:
        return f"Nada pendente para {name}: o tempo é livre."
    lines = [f"Proposta para {name} (nada foi marcado):"]
    for slot in data.slots:
        note = f", {slot.note}" if slot.note else ""
        kind = "PROPOSTA" if slot.proposed else "já marcado"
        lines.append(f"- {slot.start} às {slot.end} {slot.title}{note} ({kind})")
    if data.left:
        lines.append(f"Não coube: {', '.join(data.left)}.")
    return "\n".join(lines)


class DayPlanModule(Module):
    name = "plano"

    @action(
        "dia",
        "Organiza o dia: encaixa hábitos e tarefas em aberto nas horas livres, sem marcar nada."
        " Para “organiza meu dia” e “o que dá para fazer agora?”",
        args=PlanArgs,
        result=DayProposal,
        text_arg="date",
        needs_ok=False,
        reads=True,
    )
    def dia(self, ctx: Context, args: PlanArgs) -> Response[DayProposal]:
        data = propose(ctx, args)
        return Response.success(_text(data, data.date == ctx.today), data)
