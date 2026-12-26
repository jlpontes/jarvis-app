"""O que o Jarvis percebe sozinho. Cada função olha os dados e oferece algo de um toque.

São regras simples, sem IA: dá para explicar cada uma, e nenhuma muda nada antes do ok.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta

from jarvis.core.command import Command
from jarvis.core.holidays import holiday
from jarvis.core.module import Context
from jarvis.core.text import WEEKDAYS, plain
from jarvis.modules.agenda.models import Event
from jarvis.modules.agenda.module import events_between, holidays_between
from jarvis.modules.agenda.repository import AgendaRepository
from jarvis.modules.dayplan.exams import STUDY, Work, exams_until, subject_words
from jarvis.modules.dayplan.module import free_time
from jarvis.modules.routine.models import Mode, Unit
from jarvis.modules.routine.plan import KEPT, Planner, monday_of
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.tasks.models import TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

SOON = timedelta(days=10)
MANY_LATE = 3
QUIET = timedelta(days=1)
_CLASS_WORDS = ("aula", "disciplina", "faculdade", "laboratorio")
_TRIP_WORDS = ("viagem", "voo")
STUDY_AHEAD = timedelta(days=10)
STUDY_LENGTH = 50
GIFT = timedelta(days=3)
SESSION, GET_READY = 60, 30
WORK_END, REST_START = 18 * 60, 9 * 60  # em minutos: nos dias úteis, só depois do expediente


@dataclass(frozen=True)
class Offer:
    key: str  # a mesma situação tem sempre a mesma chave: assim o "não" é lembrado
    title: str
    detail: str
    accept: str
    commands: list[Command] = field(default_factory=list[Command])
    undo: list[Command] = field(default_factory=list[Command])
    undo_created: bool = False  # desfazer apaga o que os comandos criaram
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


def study_before(ctx: Context) -> Iterator[Offer]:
    """Uma prova ou entrega vem aí: separar tempo antes dela, em dias espaçados."""
    waiting = [plain(t.title) for t in TaskRepository(ctx.db).list(TaskFilter.pending, ctx.today)]
    for title, exam, work in exams_until(ctx, ctx.today + STUDY_AHEAD):
        name = plain(title)
        subject = subject_words(title)
        if any(STUDY.search(t) and (name in t or subject & subject_words(t)) for t in waiting):
            continue  # já se organizou para esta
        free: list[tuple[date, int]] = []
        for i in range(1, (exam - ctx.today).days):
            day = ctx.today + timedelta(days=i)
            if (start := _free(ctx, day, STUDY_LENGTH)) is not None:
                free.append((day, start))
        if not free:
            continue
        # Espaçado fixa mais que tudo na véspera: o primeiro, o do meio e o último dia livre.
        chosen = list(dict.fromkeys([free[0], free[len(free) // 2], free[-1]]))
        verb = "Adiantar" if work is Work.delivery else "Estudar"
        when = "; ".join(f"{_when(day)}, às {_clock(at)}" for day, at in chosen)
        yield Offer(
            key=f"study:{name}:{exam.isoformat()}",
            title=f"“{title}” é {_when(exam)}",
            detail=f"Separar {STUDY_LENGTH} minutos antes? {when[0].upper()}{when[1:]}.",
            accept="Separar",
            commands=[
                Command(
                    module="tarefas",
                    action="add",
                    args={
                        "title": f"{verb}: {title}"[:200],
                        "due_date": day.isoformat(),
                        "due_time": _clock(at),
                    },
                )
                for day, at in chosen
            ],
            undo_created=True,
        )


def week_fit(ctx: Context) -> Iterator[Offer]:
    """Hábitos de algumas vezes por semana que ainda não têm dia: achar um lugar para cada um."""
    repo = RoutineRepository(ctx.db)
    monday = monday_of(ctx.today)
    days = [ctx.today + timedelta(days=i) for i in range(7 - ctx.today.weekday())]
    planner = Planner(repo, monday, days[-1])
    events = events_between(ctx, days[0], days[-1])
    taken: set[date] = set()  # um por dia: dois no mesmo dia seriam empurrar
    found: list[tuple[str, int, list[tuple[date, int]]]] = []
    habits = [h for h in planner.habits.values() if h.weekly_target and h.unit is not Unit.pages]
    for habit in sorted(habits, key=lambda h: -(h.weekly_target or 0)):
        week = [monday + timedelta(days=i) for i in range(7)]
        done = {d for d in week if d <= ctx.today and planner.level(d, habit.id) in KEPT}
        marked = {e.date for e in events if plain(habit.name) in plain(e.title)}
        asked = {
            d: next((i for i in planner.mode_on(d)[0].items if i.habit_id == habit.id), None)
            for d in days
        }
        marked |= {d for d, item in asked.items() if item and item.start_time}
        missing = (habit.weekly_target or 0) - len(done | marked)
        free: list[tuple[date, int]] = []
        for day, item in asked.items():
            if item is None or day in done | marked | taken:
                continue
            length = (item.target if habit.unit is Unit.minutes else None) or SESSION
            if (at := _free(ctx, day, length)) is not None:
                free.append((day, at))
        if missing > 0 and free:
            chosen = _spread(free, missing)
            taken |= {day for day, _ in chosen}
            minutes = asked[chosen[0][0]]
            length = minutes.target if minutes and habit.unit is Unit.minutes else None
            found.append((habit.name, length or SESSION, chosen))
    if not found:
        return
    lines = [f"{n}: {'; '.join(f'{_when(d)}, às {_clock(a)}' for d, a in c)}." for n, _, c in found]
    yield Offer(
        key="week",
        title="Ainda dá para encaixar nesta semana",
        detail=f"{' '.join(lines)} Marcar na agenda?",
        accept="Marcar",
        commands=[
            Command(
                module="agenda",
                action="criar",
                args={
                    "title": name,
                    "date": day.isoformat(),
                    "start_time": _clock(at),
                    "end_time": _clock(at + length),
                },
            )
            for name, length, chosen in found
            for day, at in chosen
        ],
        undo_created=True,
        renews=1,  # marcada, some sozinha; na semana que vem, de novo
    )


def _free(ctx: Context, day: date, length: int) -> int | None:
    """A primeira hora livre: nos dias úteis, depois do expediente; hoje, daqui a pouco."""
    start = REST_START if day.weekday() > 4 or holiday(day) else WORK_END
    if day == ctx.today:
        now = ctx.local_now
        start = max(start, now.hour * 60 + now.minute + GET_READY)
    return free_time(ctx, day, start, length)


def _spread[T](options: list[T], count: int) -> list[T]:
    """`count` itens, o mais longe possível um do outro."""
    if count >= len(options):
        return options
    if count == 1:
        return [options[len(options) // 2]]
    return [options[round(i * (len(options) - 1) / (count - 1))] for i in range(count)]


def gift_before(ctx: Context) -> Iterator[Offer]:
    """O aniversário de alguém vem aí: um lembrete a tempo de comprar o presente."""
    waiting = [plain(t.title) for t in TaskRepository(ctx.db).list(TaskFilter.pending, ctx.today)]
    for event in events_between(ctx, ctx.today + timedelta(days=2), ctx.today + SOON):
        name = plain(event.title)
        if "aniversario" not in name or re.search(r"\bmeu aniversario\b", name):
            continue
        if any(name in title for title in waiting):
            continue
        day = max(ctx.today + timedelta(days=1), event.date - GIFT)
        yield Offer(
            key=f"gift:{name}",
            title=f"“{event.title}” é {_when(event.date)}",
            detail=f"Lembrar do presente ou da mensagem {_when(day)}?",
            accept="Lembrar",
            commands=[
                Command(
                    module="tarefas",
                    action="add",
                    args={
                        "title": f"Presente ou mensagem: {event.title}"[:200],
                        "due_date": day.isoformat(),
                    },
                )
            ],
            undo_created=True,
            renews=300,  # no ano que vem, de novo
        )


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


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


def quiet_calendar(ctx: Context) -> Iterator[Offer]:
    """Um calendário assinado parou de responder: a agenda pode estar velha sem parecer."""
    for feed in AgendaRepository(ctx.db).feeds():
        if feed.error and (feed.fetched_at is None or ctx.now - feed.fetched_at > QUIET):
            since = (
                f"A última cópia é de {feed.fetched_at.astimezone(ctx.tz):%d/%m}."
                if feed.fetched_at
                else "Ainda não consegui ler nenhuma vez."
            )
            yield Offer(
                key=f"calendar:{feed.name}",
                title=f"O calendário {feed.name} parou de atualizar",
                detail=f"{since} O endereço pode ter mudado: no Mac, rode make agenda.",
                accept="Ver",
                link="/agenda",
                again=3,
            )


# Na ordem em que aparecem.
SOURCES: list[Source] = [
    nothing_on_holiday,
    study_before,
    week_fit,
    gift_before,
    holiday_mode,
    mode_from_agenda,
    late_tasks,
    quiet_calendar,
]
