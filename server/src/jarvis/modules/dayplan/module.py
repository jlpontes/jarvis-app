"""Módulo "plano": encaixa o que falta fazer nas horas livres do dia.

Propor não grava nada. Com o ok da pessoa, `marcar` põe a hora nas tarefas e os hábitos na agenda.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import JsonValue

from jarvis.core.command import Arguments, Command, Response
from jarvis.core.errors import JarvisError
from jarvis.core.holidays import holiday
from jarvis.core.module import Context, FollowUp, Module, Undo, action
from jarvis.core.text import WEEKDAYS, from_outside, plain
from jarvis.modules.agenda.module import events_between
from jarvis.modules.agenda.repository import AgendaRepository
from jarvis.modules.dayplan.models import (
    DayProposal,
    MarkArgs,
    Marked,
    MarkSlot,
    MarkStudyArgs,
    PlanArgs,
    Slot,
    SlotKind,
    StudyArgs,
    StudyPlan,
    TaskBefore,
    UnmarkArgs,
)
from jarvis.modules.dayplan.study import LENGTH as STUDY_LENGTH
from jarvis.modules.dayplan.study import plan_week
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
GET_READY = 30
WORK_END, REST_START = 18 * 60, 9 * 60  # nos dias úteis, só depois do expediente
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
        _slot(
            e.start_time,
            e.end_time,
            EVENT_LENGTH,
            from_outside(e.title) if e.source else e.title,
            SlotKind.event,
            note=from_outside(e.place) if e.source and e.place else e.place,
        )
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


def quiet_time(ctx: Context, day: date, length: int) -> int | None:
    """A primeira hora livre: nos dias úteis, depois do expediente; hoje, daqui a pouco."""
    start = REST_START if day.weekday() > 4 or holiday(day) else WORK_END
    if day == ctx.today:
        now = ctx.local_now
        start = max(start, now.hour * 60 + now.minute + GET_READY)
    return free_time(ctx, day, start, length)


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


def _day_name(day: date, today: date) -> str:
    return "hoje" if day == today else f"{WEEKDAYS[day.weekday()]}, {day:%d/%m}"


def _text(data: DayProposal, name: str) -> str:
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


def _study_text(data: StudyPlan, today: date) -> str:
    until = f"de {data.start:%d/%m} a {data.end:%d/%m}"
    more: list[str] = []
    if data.ready:
        more.append(f"Já estava marcado: {'; '.join(from_outside(r) for r in data.ready)}.")
    if data.left:
        more.append(f"Não coube: {', '.join(from_outside(name) for name in data.left)}.")
    if data.sessions:
        lines = [f"Proposta de estudo {until}, em sessões de {data.minutes} min, sem marcar nada:"]
        lines += [
            f"- {_day_name(s.date, today)}, às {s.start}: {from_outside(s.title)} ({s.reason})"
            for s in data.sessions
        ]
        return "\n".join([*lines, *more])
    if more:
        return "\n".join([f"Nada novo a propor {until}.", *more])
    return (
        f"Não achei prova, entrega nem aula na agenda {until}."
        " Quais matérias entram no plano de estudos?"
    )


type Dispatch = Callable[[Command, Context], Response[Any]]


class DayPlanModule(Module):
    name = "plano"

    def __init__(self, dispatch: Dispatch) -> None:
        self._dispatch = dispatch

    def follow_up(self, ctx: Context, action: str, data: Any) -> FollowUp | None:
        if action == "estudos" and isinstance(data, StudyPlan) and data.sessions:
            sessions: list[JsonValue] = [
                {"title": s.title, "date": s.date.isoformat(), "start": s.start}
                for s in data.sessions
            ]
            return FollowUp(
                command=Command(
                    module=self.name, action="marcar_estudos", args={"sessions": sessions}
                ),
                title="Marcar os estudos",
                target=f"De {data.start:%d/%m} a {data.end:%d/%m}",
                changes=[
                    f"{_day_name(s.date, ctx.today).capitalize()}, {s.start} {s.title}"
                    for s in data.sessions
                ],
            )
        if action != "dia" or not isinstance(data, DayProposal):
            return None
        slots = [s for s in data.slots if s.proposed and s.id is not None]
        if not slots:
            return None
        args = MarkArgs(
            date=data.date,
            slots=[
                MarkSlot(kind=s.kind, id=s.id or 0, title=s.title, start=s.start, end=s.end)
                for s in slots
            ],
        )
        return FollowUp(
            command=Command(module=self.name, action="marcar", args=args.model_dump(mode="json")),
            title="Marcar este plano",
            target=_day_name(data.date, ctx.today).capitalize(),
            changes=[
                f"{s.start} {s.title}: aviso na hora"
                if s.kind is SlotKind.task
                else f"{s.start} às {s.end} {s.title}: na agenda"
                for s in slots
            ],
        )

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if action not in ("marcar", "marcar_estudos"):
            return None

        def back(made: Marked) -> Command | None:
            if not made.marked:
                return None
            sent = made.undo.model_dump(mode="json")
            return Command(module=self.name, action="desmarcar", args=sent)

        return back

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        args = UnmarkArgs.model_validate(undo.args)
        ids = [*(t.id for t in args.tasks), *args.created]
        tasks = [TaskRepository(ctx.db).find(i) for i in ids]
        events = [AgendaRepository(ctx.db).find(i) for i in args.events]
        if not any([*tasks, *events]):
            return None
        return {"tasks": [str(t) for t in tasks], "events": [str(e) for e in events]}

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
        return Response.success(_text(data, _day_name(data.date, ctx.today)), data)

    @action(
        "marcar",
        "Marca o plano do dia: hora nas tarefas, e os hábitos na agenda",
        args=MarkArgs,
        result=Marked,
        for_ai=False,
    )
    def marcar(self, ctx: Context, args: MarkArgs) -> Response[Marked]:
        if args.date < ctx.today:
            raise JarvisError("Esse dia já passou. Peça um plano novo.")
        now = f"{ctx.local_now:%H:%M}" if args.date == ctx.today else ""
        before, events = list[TaskBefore](), list[int]()
        marked, skipped = list[str](), list[str]()
        with ctx.db.transaction():  # o plano inteiro, ou nada
            for slot in args.slots:
                command = None if slot.start < now else self._command(ctx, args.date, slot)
                if command is None:
                    skipped.append(slot.title)
                    continue
                if slot.kind is SlotKind.task and (task := TaskRepository(ctx.db).find(slot.id)):
                    before.append(
                        TaskBefore(id=task.id, due_date=task.due_date, due_time=task.due_time)
                    )
                made = self._run(ctx, command)
                if slot.kind is SlotKind.habit:
                    events.append(made.id)
                marked.append(f"{slot.start} {slot.title}")
        data = Marked(marked=marked, skipped=skipped, undo=UnmarkArgs(tasks=before, events=events))
        said = f"Marcado: {', '.join(marked)}." if marked else "Nada para marcar."
        if skipped:
            said += f" Ficou de fora, porque mudou ou a hora passou: {', '.join(skipped)}."
        return Response.success(said, data)

    @action(
        "estudos",
        "Monta o plano de estudos da semana, com as provas, as entregas e as horas livres, sem"
        " marcar nada. Para “prepara meu plano de estudos”",
        args=StudyArgs,
        result=StudyPlan,
        needs_ok=False,
        reads=True,
    )
    def estudos(self, ctx: Context, args: StudyArgs) -> Response[StudyPlan]:
        def free(day: date) -> str | None:
            at = quiet_time(ctx, day, STUDY_LENGTH)
            return None if at is None else _clock(at)

        data = plan_week(ctx, args, free)
        return Response.success(_study_text(data, ctx.today), data)

    @action(
        "marcar_estudos",
        "Marca o plano de estudos: uma tarefa com hora para cada sessão",
        args=MarkStudyArgs,
        result=Marked,
        for_ai=False,
    )
    def marcar_estudos(self, ctx: Context, args: MarkStudyArgs) -> Response[Marked]:
        now = f"{ctx.local_now:%Y-%m-%d %H:%M}"
        pending = TaskRepository(ctx.db).list(TaskFilter.pending, ctx.today)
        there = {(plain(t.title), t.due_date) for t in pending}
        created, marked, skipped = list[int](), list[str](), list[str]()
        with ctx.db.transaction():  # o plano inteiro, ou nada
            for item in args.sessions:
                name = f"{item.date:%d/%m} {item.start} {item.title}"
                past = f"{item.date} {item.start}" < now
                if past or (plain(item.title), item.date) in there:
                    skipped.append(name)
                    continue
                sent: Arguments = {
                    "title": item.title,
                    "due_date": item.date.isoformat(),
                    "due_time": item.start,
                }
                created.append(
                    self._run(ctx, Command(module="tarefas", action="add", args=sent)).id
                )
                marked.append(name)
        undo = UnmarkArgs(tasks=[], events=[], created=created)
        said = f"Marcado: {'; '.join(marked)}." if marked else "Nada para marcar."
        if skipped:
            said += f" Ficou de fora, porque já existe ou a hora passou: {'; '.join(skipped)}."
        return Response.success(said, Marked(marked=marked, skipped=skipped, undo=undo))

    @action(
        "desmarcar",
        "Desfaz um plano marcado: as tarefas voltam ao prazo de antes",
        args=UnmarkArgs,
        result=None,
        for_ai=False,
    )
    def desmarcar(self, ctx: Context, args: UnmarkArgs) -> Response[None]:
        with ctx.db.transaction():
            for task in args.tasks:
                if TaskRepository(ctx.db).find(task.id):  # apagada depois: não há o que desfazer
                    sent = task.model_dump(mode="json")
                    self._run(ctx, Command(module="tarefas", action="editar", args=sent))
            for event in args.events:
                if AgendaRepository(ctx.db).find(event):
                    self._run(ctx, Command(module="agenda", action="remover", args={"id": event}))
            for task_id in args.created:
                if TaskRepository(ctx.db).find(task_id):
                    self._run(
                        ctx, Command(module="tarefas", action="remover", args={"id": task_id})
                    )
        said = "Os estudos saíram das tarefas." if args.created else "O dia voltou a ser como era."
        return Response.success(said, None)

    def _run(self, ctx: Context, command: Command) -> Any:
        response = self._dispatch(command, ctx)
        if not response.ok:
            raise JarvisError(response.message)
        return response.data

    @staticmethod
    def _command(ctx: Context, day: date, slot: MarkSlot) -> Command | None:
        """None = desde a proposta, isto já foi feito, apagado ou ganhou outra hora."""
        if slot.kind is SlotKind.task:
            task = TaskRepository(ctx.db).find(slot.id)
            if task is None or task.done or (task.due_date == day and task.due_time):
                return None
            sent: dict[str, Any] = {"id": task.id, "due_time": slot.start}
            if task.due_date != day:
                sent["due_date"] = day.isoformat()
            return Command(module="tarefas", action="editar", args=sent)
        if slot.kind is not SlotKind.habit or plain(slot.title) in {
            plain(e.title) for e in events_between(ctx, day, day) if e.start_time
        }:
            return None
        sent = {
            "title": slot.title,
            "date": day.isoformat(),
            "start_time": slot.start,
            "end_time": slot.end,
        }
        return Command(module="agenda", action="criar", args=sent)
