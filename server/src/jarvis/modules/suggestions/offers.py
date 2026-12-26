"""O que o Jarvis percebe sozinho. Cada função olha os dados e oferece algo de um toque.

São regras simples, sem IA: dá para explicar cada uma, e nenhuma muda nada antes do ok.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta

from jarvis.core.command import Command
from jarvis.core.holidays import holiday
from jarvis.core.module import Context
from jarvis.core.text import WEEKDAYS, plain
from jarvis.modules.agenda.models import Event
from jarvis.modules.agenda.module import events_between, holidays_between
from jarvis.modules.routine.models import Mode
from jarvis.modules.routine.plan import Planner
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.tasks.models import TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

SOON = timedelta(days=10)
MANY_LATE = 3
_CLASS_WORDS = ("aula", "disciplina", "faculdade", "laboratorio")
_TRIP_WORDS = ("viagem", "voo")


@dataclass(frozen=True)
class Offer:
    key: str  # a mesma situação tem sempre a mesma chave: assim o "não" é lembrado
    title: str
    detail: str
    accept: str
    commands: list[Command] = field(default_factory=list[Command])
    undo: list[Command] = field(default_factory=list[Command])
    link: str | None = None  # em vez de fazer algo, abre a tela certa
    again: int = 1  # aberta a tela e não resolvido, em quantos dias volta
    renews: int | None = None  # aceita, em quantos dias a mesma situação pode voltar


type Source = Callable[[Context], Iterator[Offer]]


def _when(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]}, {day:%d/%m}"


def _mode(modes: list[Mode], name: str) -> Mode | None:
    return next((m for m in modes if plain(m.name) == name), None)


def holiday_mode(ctx: Context) -> Iterator[Offer]:
    """Um feriado vem aí e a rotina ainda pede um dia de trabalho."""
    repo = RoutineRepository(ctx.db)
    modes = repo.modes()
    rest = _mode(modes, "fim de semana")
    if repo.holiday_mode() or rest is None or not any(m.items for m in modes):
        return
    planner = Planner(repo, ctx.today, ctx.today + SOON)
    for found in holidays_between(ctx.today, ctx.today + SOON):
        if planner.mode_on(found.date)[0].id != rest.id:
            day = _when(found.date)
            yield Offer(
                key="holiday-mode",
                title=f"{day[0].upper()}{day[1:]} é feriado: {found.name}",
                detail=f"Usar o modo {rest.name} nos feriados nacionais?",
                accept="Usar",
                commands=[_routine("modo_feriado", mode_id=rest.id)],
                undo=[_routine("modo_feriado", mode_id=None)],
            )
            return


def _routine(action: str, **args: int | str | None) -> Command:
    return Command(module="rotina", action=action, args=dict(args))


def _looks_like(event: Event, words: tuple[str, ...]) -> bool:
    found = plain(event.title).split()
    return any(word in found for word in words)


def mode_from_agenda(ctx: Context) -> Iterator[Offer]:
    """Aula ou viagem na agenda num dia em que a rotina ainda está no modo comum."""
    repo = RoutineRepository(ctx.db)
    modes = repo.modes()
    linked = {plain(link.name) for link in repo.links()}
    end = ctx.today + timedelta(days=14)
    planner = Planner(repo, ctx.today, end)
    events = events_between(ctx, ctx.today, end)
    seen: set[str] = set()
    for event in events:
        name = plain(event.title)
        if name in seen or name in linked:
            continue
        seen.add(name)
        days = [e.date for e in events if plain(e.title) == name]
        repeats = event.weekly or len({d.weekday() for d in days}) < len(days)
        evening = repeats and event.until and (event.start_time or "") >= "18:00"
        if _looks_like(event, _TRIP_WORDS):
            mode = _mode(modes, "viagem")
        elif repeats and (evening or _looks_like(event, _CLASS_WORDS)):
            mode = _mode(modes, "aula")
        else:
            continue
        if mode is None or all(planner.mode_on(d)[0].id == mode.id for d in days):
            continue
        weekdays = list(dict.fromkeys(WEEKDAYS[d.weekday()] for d in days))
        every = "todo" if days[0].weekday() > 4 else "toda"
        when = f"{every} {' e '.join(weekdays)}" if repeats else f"para {_when(days[0])}"
        yield Offer(
            key=f"mode:{name}",
            title=f"“{event.title}” está na agenda {when}",
            detail=f"Usar o modo {mode.name} nos dias em que ele acontece?",
            accept="Usar",
            commands=[_routine("ligar_agenda", title=event.title, mode_id=mode.id)],
            undo=[_routine("ligar_agenda", title=event.title, mode_id=None)],
        )


def nothing_on_holiday(ctx: Context) -> Iterator[Offer]:
    """Um compromisso semanal cai num feriado: provavelmente não tem."""
    for event in events_between(ctx, ctx.today, ctx.today + timedelta(days=7)):
        name = holiday(event.date)
        if event.weekly and event.id is not None and name:
            args: dict[str, int | str] = {"id": event.id, "date": event.date.isoformat()}
            yield Offer(
                key=f"skip:{event.key}",
                title=f"“{event.title}” cai no feriado de {_when(event.date)}",
                detail=f"{name}. Marcar que nesse dia não tem?",
                accept="Não tem",
                commands=[Command(module="agenda", action="pular", args=dict(args))],
                undo=[Command(module="agenda", action="voltar", args=dict(args))],
            )


def late_tasks(ctx: Context) -> Iterator[Offer]:
    """Várias tarefas com o prazo para trás: trazer todas para hoje de uma vez."""
    waiting = TaskRepository(ctx.db).list(TaskFilter.today, ctx.today)
    late = [t for t in waiting if t.due_date and t.due_date < ctx.today]
    if len(late) < MANY_LATE:
        return
    names = ", ".join(t.title for t in late[:3]) + (", ..." if len(late) > 3 else "")

    def move(task_id: int, day: date) -> Command:
        args: dict[str, int | str] = {"id": task_id, "due_date": day.isoformat()}
        return Command(module="tarefas", action="editar", args=dict(args))

    yield Offer(
        key="late",
        title=f"{len(late)} tarefas de dias anteriores",
        detail=f"{names}. Trazer para hoje?",
        accept="Trazer",
        commands=[move(t.id, ctx.today) for t in late],
        undo=[move(t.id, t.due_date) for t in late if t.due_date],
        renews=1,
    )


# Na ordem em que aparecem.
SOURCES: list[Source] = [nothing_on_holiday, holiday_mode, mode_from_agenda, late_tasks]
