"""O plano de estudos de uma semana: poucas sessões curtas, espalhadas, com hora livre de verdade.

Regras simples, sem IA: prova pede três sessões antes dela, entrega pede duas, e uma matéria sem
data marcada pede uma. Uma por dia: espaçar fixa mais, e um dia ruim não derruba a semana.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.text import plain
from jarvis.modules.agenda.module import events_between
from jarvis.modules.dayplan.exams import STUDY, Work, exams_until, subject_words
from jarvis.modules.dayplan.models import StudyArgs, StudyPlan, StudySession
from jarvis.modules.routine.plan import monday_of
from jarvis.modules.tasks.models import Task, TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

LENGTH = 50
MOST = 5  # sobra pelo menos um respiro na semana
AFTER = timedelta(days=10)  # uma prova logo depois da semana já pede estudo nela
NEEDS = {Work.exam: 3, Work.delivery: 2}
_CLASS_OF = re.compile(r"^aulas? d[eao]s? ", re.IGNORECASE)
_CLASS = re.compile(r"\b(?:aula|disciplina|faculdade|laboratorio)\b")

type Free = Callable[[date], str | None]  # a primeira hora livre do dia


@dataclass
class _Topic:
    title: str  # como vai na tarefa
    subject: str
    reason: str
    before: date | None  # estudar até a véspera
    need: int
    verb: str = "Estudar"


def _days(ctx: Context, week: date | None) -> list[date]:
    """A semana pedida, sem o que já passou; sem pedir, os próximos sete dias."""
    start = monday_of(week) if week else ctx.today
    days = [start + timedelta(days=i) for i in range(7)]
    left = [day for day in days if day >= ctx.today]
    if not left:
        raise JarvisError("Essa semana já passou.")
    return left


def _same(subject: str, other: str) -> bool:
    """ "Cálculo" e "Prova de Cálculo II" são a mesma matéria."""
    words = subject_words(subject)
    return bool(words & subject_words(other)) if words else plain(subject) in plain(other)


def _classes(ctx: Context, days: list[date]) -> list[str]:
    """As aulas da semana na agenda, uma vez cada."""
    events = events_between(ctx, days[0], days[-1])
    names = [e.title for e in events if e.weekly and (e.until or _CLASS.search(plain(e.title)))]
    short = [_CLASS_OF.sub("", name) for name in names]
    return list({plain(name): name for name in short}.values())


def _topics(ctx: Context, days: list[date], subjects: list[str]) -> list[_Topic]:
    topics = [
        _Topic(
            title=title,
            subject=title,
            reason=f"{'entrega' if work is Work.delivery else 'prova'} em {day:%d/%m}",
            before=day,
            need=NEEDS[work],
            verb="Adiantar" if work is Work.delivery else "Estudar",
        )
        for title, day, work in exams_until(ctx, days[-1] + AFTER)
        if day > days[0] and (not subjects or any(_same(name, title) for name in subjects))
    ]
    others = subjects or _classes(ctx, days)
    topics += [
        _Topic(title=name, subject=name, reason="você pediu" if subjects else "aula na agenda",
               before=None, need=1)
        for name in others
        if not any(_same(name, topic.subject) for topic in topics)
    ]  # fmt: skip
    return topics


def _shared(topics: list[_Topic], room: int) -> None:
    """Falta dia para tudo: tira de quem tem mais, e por último das que vêm depois."""
    while sum(topic.need for topic in topics) > room:
        most = max(topic.need for topic in topics)
        next(topic for topic in reversed(topics) if topic.need == most).need -= 1


def spread[T](options: list[T], count: int) -> list[T]:
    """`count` itens, o mais longe possível um do outro."""
    if count >= len(options):
        return options
    if count == 1:
        return [options[len(options) // 2]]
    return [options[round(i * (len(options) - 1) / (count - 1))] for i in range(count)]


def plan_week(ctx: Context, args: StudyArgs, free: Free) -> StudyPlan:
    days = _days(ctx, args.week)
    subjects = list({plain(name): name for name in args.subjects}.values())
    topics = _topics(ctx, days, subjects)
    waiting = TaskRepository(ctx.db).list(TaskFilter.pending, ctx.today)
    ready = [t for t in waiting if t.due_date in days and STUDY.search(plain(t.title))]
    for topic in topics:  # o que já está marcado conta
        topic.need = max(0, topic.need - sum(_same(topic.subject, t.title) for t in ready))
    busy = {t.due_date for t in ready}
    open_: dict[date, str] = {}
    for day in days:
        if day not in busy and (start := free(day)):
            open_[day] = start
    wanted = [topic for topic in topics if topic.need]
    _shared(topics, max(0, min(MOST - len(busy), len(open_))))

    sessions, placed = list[StudySession](), set[str]()

    def place(topic: _Topic, day: date) -> None:
        placed.add(topic.title)
        title = f"{topic.verb}: {topic.title}"[:200]
        start = open_.pop(day)
        sessions.append(StudySession(title=title, reason=topic.reason, date=day, start=start))

    for topic in topics:  # as provas primeiro, da mais próxima em diante
        if topic.before and topic.need:
            for day in spread([d for d in open_ if d < topic.before], topic.need):
                place(topic, day)
    # As sem data dividem o que sobrou entre elas: cada uma sozinha escolheria o dia do meio.
    rest = [topic for topic in topics if topic.need and not topic.before]
    if rest:
        for topic, day in zip(rest, spread(list(open_), len(rest)), strict=False):
            place(topic, day)
    return StudyPlan(
        start=days[0],
        end=days[-1],
        minutes=LENGTH,
        sessions=sorted(sessions, key=lambda s: s.date),
        ready=[_ready(t) for t in sorted(ready, key=lambda t: (t.due_date or days[0], t.id))],
        left=[topic.title for topic in wanted if topic.title not in placed],
    )


def _ready(task: Task) -> str:
    when = f"{task.due_date:%d/%m}" if task.due_date else ""
    return f"{task.title} ({when}{f' às {task.due_time}' if task.due_time else ''})"
