"""Módulo "revisao": uma linha por dia e a revisão da semana."""

from collections.abc import Callable, Mapping
from datetime import date, datetime, time, timedelta
from typing import ClassVar

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import WEEKDAYS
from jarvis.modules.agenda.module import events_between
from jarvis.modules.finance.models import CategoryTotal, Kind
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.learning.repository import LearningRepository
from jarvis.modules.review import migrations
from jarvis.modules.review.models import (
    CloseDayArgs,
    DayNote,
    NoArgs,
    PastReview,
    Rituals,
    SaveDayArgs,
    SaveWeekArgs,
    WeekArgs,
    WeekFacts,
    WeekReview,
    WriteArgs,
)
from jarvis.modules.review.repository import ReviewRepository
from jarvis.modules.routine.plan import complete_habits, monday_of, usual_habits, week
from jarvis.modules.tasks.repository import TaskRepository
from jarvis.modules.training.repository import TrainingRepository

WEEK = timedelta(weeks=1)
SUNDAY = 6


def waiting_review(ctx: Context) -> date | None:
    """A semana que espera revisão: no domingo, a que termina; na segunda, a que passou."""
    today = ctx.today
    if today.weekday() not in (0, SUNDAY):
        return None
    start = monday_of(today - timedelta(days=1))
    return start if ReviewRepository(ctx.db).review(start) is None else None


class ReviewModule(Module):
    name = "revisao"
    private: ClassVar[Mapping[str, str]] = {
        "anotar": "Diário do dia anotado.",
        "salvar_dia": "Diário do dia corrigido.",
        "fechar_dia": "Dia fechado.",
        "salvar_semana": "Revisão da semana concluída.",
    }

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    @action(
        "hoje",
        "A nota de hoje, o tema da semana e se há revisão esperando",
        args=NoArgs,
        result=Rituals,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def hoje(self, ctx: Context, args: NoArgs) -> Response[Rituals]:
        repo = ReviewRepository(ctx.db)
        last = repo.review(monday_of(ctx.today) - WEEK)
        data = Rituals(
            note=repo.note(ctx.today),
            focus=last.focus if last else None,
            review_week=waiting_review(ctx),
            usual=usual_habits(ctx, ctx.today),
        )
        return Response.success("Rituais de hoje.", data)

    @action(
        "anotar",
        "Escreve no diário do dia como foi o dia. Só quando a pessoa fala em diário",
        args=WriteArgs,
        result=DayNote,
        text_arg="text",
        needs_ok=False,
    )
    def anotar(self, ctx: Context, args: WriteArgs) -> Response[DayNote]:
        """Acrescenta ao que já havia no dia."""
        day = self._past(ctx, args.date)
        repo = ReviewRepository(ctx.db)
        with ctx.db.transaction():
            before = repo.note(day)
            text = f"{before}\n{args.text}" if before else args.text
            if len(text) > 4000:
                raise JarvisError("A nota desse dia já está longa demais.")
            repo.set_note(day, text, ctx.now)
        return Response.success(
            f"No diário de {day:%d/%m}: {args.text}", DayNote(date=day, text=text)
        )

    @action(
        "salvar_dia",
        "Troca a nota de um dia. Vazio apaga",
        args=SaveDayArgs,
        result=Rituals,
        for_ai=False,
    )
    def salvar_dia(self, ctx: Context, args: SaveDayArgs) -> Response[Rituals]:
        ReviewRepository(ctx.db).set_note(self._past(ctx, args.date), args.text, ctx.now)
        message = "Dia fechado." if args.text else "Nota apagada."
        return Response.success(message, self.hoje(ctx, NoArgs()).data or Rituals.model_construct())

    @action(
        "fechar_dia",
        "Registra de uma vez os hábitos escolhidos e a nota do dia",
        args=CloseDayArgs,
        result=Rituals,
        for_ai=False,
    )
    def fechar_dia(self, ctx: Context, args: CloseDayArgs) -> Response[Rituals]:
        day = self._past(ctx, args.date)
        with ctx.db.transaction():
            names = complete_habits(ctx, args.habits, day)
            if "text" in args.model_fields_set:
                ReviewRepository(ctx.db).set_note(day, args.text, ctx.now)
        done = f" Registrado: {', '.join(names)}." if names else ""
        data = self.hoje(ctx, NoArgs()).data
        assert data is not None
        return Response.success(f"Dia fechado.{done}", data)

    @staticmethod
    def _past(ctx: Context, day: date | None) -> date:
        day = day or ctx.today
        if day > ctx.today:
            raise JarvisError("Esse dia ainda não chegou.")
        return day

    @action(
        "semana",
        "A revisão de uma semana: hábitos, Norte, gastos, tarefas feitas, treinos, diário e"
        " aprendizados. Para “como foi minha semana?”",
        args=WeekArgs,
        result=WeekReview,
        needs_ok=False,
        reads=True,
    )
    def semana(self, ctx: Context, args: WeekArgs) -> Response[WeekReview]:
        return self._review(ctx, monday_of(args.date or ctx.today))

    def _review(
        self, ctx: Context, start: date, message: str | None = None
    ) -> Response[WeekReview]:
        repo = ReviewRepository(ctx.db)
        current, before = week(ctx, start), week(ctx, start - WEEK)
        saved, previous = repo.review(start), repo.review(start - WEEK)
        data = WeekReview(
            week=current,
            kept=sum(h.count for h in current.habits),
            kept_before=sum(h.count for h in before.habits),
            north_before=before.north.week_minutes,
            ongoing=ctx.today <= start + timedelta(days=6),
            facts=_facts(ctx, start),
            facts_before=_facts(ctx, start - WEEK),
            notes=repo.notes(start, start + timedelta(days=6)),
            learnings=LearningRepository(ctx.db).between(start, start + timedelta(days=6)),
            next_days=week(ctx, start + WEEK).days,
            next_events=events_between(ctx, start + WEEK, start + WEEK + timedelta(days=6)),
            current_focus=previous.focus if previous else None,
            learned=saved.learned if saved else None,
            focus=saved.focus if saved else None,
            done_at=saved.done_at if saved else None,
        )
        return Response.success(message or _text(data, ctx.today), data)

    @action(
        "salvar_semana",
        "Conclui a revisão da semana",
        args=SaveWeekArgs,
        result=WeekReview,
        for_ai=False,
    )
    def salvar_semana(self, ctx: Context, args: SaveWeekArgs) -> Response[WeekReview]:
        start = monday_of(args.date or ctx.today)
        if start > ctx.today:
            raise JarvisError("Essa semana ainda não começou.")
        ReviewRepository(ctx.db).save_review(start, args.learned, args.focus, ctx.now)
        return self._review(ctx, start, "Semana revista.")

    @action(
        "historico",
        "As revisões das semanas passadas, com o que a pessoa aprendeu",
        args=NoArgs,
        result=list[PastReview],
        needs_ok=False,
        reads=True,
    )
    def historico(self, ctx: Context, args: NoArgs) -> Response[list[PastReview]]:
        reviews = ReviewRepository(ctx.db).history(52)
        lines = [
            f"Semana de {r.week:%d/%m/%Y}. Aprendi: {r.learned or 'nada anotado'}."
            f" Tema seguinte: {r.focus or 'nenhum'}."
            for r in reviews[:8]
        ]
        return Response.success("\n".join(lines) or "Nenhuma revisão ainda.", reviews)


def _facts(ctx: Context, start: date) -> WeekFacts:
    end = start + timedelta(days=6)
    found = TransactionRepository(ctx.db).between(f"{start:%Y-%m}", f"{end:%Y-%m}")
    totals: dict[str, int] = {}
    for item in found:
        if item.kind is Kind.expense and start <= item.date <= end:
            totals[item.category] = totals.get(item.category, 0) + item.amount_cents
    midnight = datetime.combine(start, time.min, ctx.tz)
    return WeekFacts(
        spent_cents=sum(totals.values()),
        categories=[
            CategoryTotal(category=name, total_cents=cents)
            for name, cents in sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
        tasks_done=TaskRepository(ctx.db).done_between(midnight, midnight + WEEK),
        workouts=len(TrainingRepository(ctx.db).between(start, end)),
    )


def _text(data: WeekReview, today: date) -> str:
    """Só o que aconteceu. Zero quase sempre é falta de anotar, e listar zeros soa a cobrança."""
    now, before, north = data.facts, data.facts_before, data.week.north.week_minutes
    start = f"Semana de {data.week.start:%d/%m}"
    if data.ongoing:
        start += (
            f", em andamento: hoje é {WEEKDAYS[today.weekday()]}, dia {today.weekday() + 1} de 7"
        )

    def line(name: str, value: int, previous: int, form: Callable[[int], str] = str) -> str | None:
        # Dias contra a semana inteira não é comparação justa.
        was = f" (na anterior, {form(previous)})" if previous and not data.ongoing else ""
        return f"{name}: {form(value)}{was}." if value or was else None

    facts = [
        line("Hábitos mantidos", data.kept, data.kept_before),
        *(
            f"- {h.name}: {h.count} {'dia' if h.count == 1 else 'dias'}"
            for h in data.week.habits
            if h.count
        ),
        line("Minutos no Norte", north, data.north_before),
        line("Gastos registrados", now.spent_cents, before.spent_cents, format_brl),
        "Onde mais: "
        + ", ".join(f"{c.category} {format_brl(c.total_cents)}" for c in now.categories[:3])
        + "."
        if now.categories
        else None,
        line("Tarefas concluídas", now.tasks_done, before.tasks_done),
        line("Treinos", now.workouts, before.workouts),
    ]
    found = [fact for fact in facts if fact]
    lines = [f"{start}.", *(found or ["Nada anotado nesta semana ainda."])]
    if data.notes:
        lines.append("Diário:")
        lines += [f"- {n.date:%d/%m}: {n.text}" for n in data.notes]
    if data.learnings:
        lines.append("Aprendizados anotados:")
        lines += [f"- {n.title}" for n in data.learnings]
    if data.learned:
        lines.append(f"Aprendi: {data.learned}")
    if data.focus:
        lines.append(f"Tema da semana seguinte: {data.focus}")
    return "\n".join(lines)
