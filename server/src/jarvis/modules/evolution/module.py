"""Módulo "evolucao": como as coisas mudaram com o tempo, só com o que foi registrado.

Antes do primeiro registro não há valor, e não zero: não usar o Jarvis ainda não é não ter feito.
"""

from collections.abc import Callable, Iterable, Sequence
from datetime import date

from jarvis.core.command import Response
from jarvis.core.module import Context, Module, action
from jarvis.core.text import hours, listed
from jarvis.modules.evolution.buckets import Bucket, averages, buckets
from jarvis.modules.evolution.models import (
    ChartForm,
    ChartPoint,
    ChartUnit,
    Evolution,
    Period,
    PeriodArgs,
    Series,
)
from jarvis.modules.finance.money import format_brl
from jarvis.modules.investments.module import first_day, moved_between, values_on
from jarvis.modules.investments.repository import InvestmentRepository
from jarvis.modules.learning.repository import LearningRepository
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.routine.models import Habit, Unit
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.tasks.repository import TaskRepository

type Show = Callable[[int], str]


def counted(singular: str, plural: str) -> Show:
    return lambda n: f"{n} {singular if n == 1 else plural}"


_HABIT_SHOW: dict[Unit, tuple[ChartUnit, Show]] = {
    Unit.minutes: (ChartUnit.minutes, hours),
    Unit.pages: (ChartUnit.amount, counted("página", "páginas")),
    Unit.check: (ChartUnit.amount, counted("dia", "dias")),
}


def bars(
    key: str,
    title: str,
    unit: ChartUnit,
    show: Show,
    found: Iterable[tuple[date, int]],
    first: date,
    span: Sequence[Bucket],
    period: Period,
    today: date,
) -> Series:
    """`found`: (dia, quanto). `first`: o dia do primeiro registro de todos os tempos."""
    items = list(found)
    points: list[ChartPoint] = []
    for bucket in span:
        value = (
            sum(amount for day, amount in items if bucket.start <= day <= bucket.end)
            if bucket.end >= first
            else None
        )
        points.append(
            ChartPoint(
                start=bucket.start,
                end=bucket.end,
                value=value,
                text="sem registro" if value is None else show(value),
                estimated=False,
                open=bucket.end >= today,
            )
        )
    notes = averages(points, period, show)
    return Series(key=key, title=title, form=ChartForm.bars, unit=unit, points=points, notes=notes)


def _money_line(
    key: str,
    title: str,
    span: Sequence[Bucket],
    today: date,
    values: Sequence[tuple[int | None, bool]],
    notes: list[str],
) -> Series:
    points = [
        ChartPoint(
            start=bucket.start,
            end=min(bucket.end, today),
            value=cents,
            text="sem registro" if cents is None else format_brl(cents),
            estimated=estimated,
            open=bucket.end >= today,
        )
        for bucket, (cents, estimated) in zip(span, values, strict=True)
    ]
    return Series(
        key=key,
        title=title,
        form=ChartForm.line,
        unit=ChartUnit.money,
        points=points,
        notes=notes,
    )


def _invested(ctx: Context, span: Sequence[Bucket]) -> Series | None:
    if first_day(ctx, None) is None:
        return None
    days = [min(bucket.end, ctx.today) for bucket in span]
    totals = values_on(ctx, days)
    own, company, earned = moved_between(ctx, span[0].start, ctx.today)
    parts = [f"você pôs {format_brl(own)}"]
    if company:
        parts.append(f"a empresa pôs {format_brl(company)}")
    side = "rendeu" if earned >= 0 else "perdeu"
    parts.append(f"{side} {format_brl(abs(earned))}")
    notes = [f"Neste período: {listed(parts)}."]
    # Cadastrar o que já existia faz a linha saltar, e isso não é dinheiro novo.
    joined = [
        f"{row.name}, em {day:%d/%m/%Y}"
        for row in InvestmentRepository(ctx.db).all()
        if (day := first_day(ctx, row.id)) and span[0].start < day
    ]
    if joined:
        notes.append(f"Entraram no gráfico já com saldo ou no primeiro aporte: {listed(joined)}.")
    return _money_line(
        "invested",
        "Investimentos",
        span,
        ctx.today,
        [(total.cents, total.estimated) for total in totals],
        notes,
    )


def _reserve(ctx: Context, span: Sequence[Bucket]) -> Series | None:
    known = PlanningRepository(ctx.db).reserves()
    if not known:
        return None
    values: list[tuple[int | None, bool]] = []
    for bucket in span:
        before = [cents for day, cents in known if day <= bucket.end]
        values.append((before[-1] if before else None, False))
    notes = [f"Último valor informado em {known[-1][0]:%d/%m/%Y}."]
    return _money_line("reserve", "Reserva", span, ctx.today, values, notes)


def _habits(ctx: Context, span: Sequence[Bucket], period: Period) -> list[Series]:
    repo = RoutineRepository(ctx.db)
    checkins = repo.checkins(span[0].start, ctx.today)
    firsts = repo.first_checkins()
    # Os do Norte antes; depois, na ordem em que a pessoa os criou.
    habits: list[Habit] = sorted(repo.habits(), key=lambda habit: not habit.north)
    found: list[Series] = []
    for habit in habits:
        mine = [c for c in checkins if c.habit_id == habit.id]
        if not mine:
            continue
        unit, show = _HABIT_SHOW[habit.unit]
        amounts = [(c.date, 1 if habit.unit is Unit.check else c.amount) for c in mine]
        first = firsts[habit.id]
        found.append(
            bars(
                f"habit-{habit.id}", habit.name, unit, show, amounts, first, span, period, ctx.today
            )
        )
    return found


def _counts(ctx: Context, span: Sequence[Bucket], period: Period) -> list[Series]:
    done = [moment.astimezone(ctx.tz).date() for moment in TaskRepository(ctx.db).done_moments()]
    learned = LearningRepository(ctx.db).days()
    sets = [
        ("tasks", "Tarefas concluídas", counted("tarefa", "tarefas"), done),
        ("learnings", "Anotações de aprendizado", counted("anotação", "anotações"), learned),
    ]
    return [
        bars(
            key,
            title,
            ChartUnit.amount,
            show,
            [(day, 1) for day in days],
            min(days),
            span,
            period,
            ctx.today,
        )
        for key, title, show, days in sets
        if days and max(days) >= span[0].start
    ]


def evolution(ctx: Context, period: Period) -> Evolution:
    span = buckets(period, ctx.today)
    lines = [_invested(ctx, span), _reserve(ctx, span)]
    return Evolution(
        period=period,
        start=span[0].start,
        end=ctx.today,
        series=[
            *[line for line in lines if line is not None],
            *_habits(ctx, span, period),
            *_counts(ctx, span, period),
        ],
    )


def _line(series: Series) -> str:
    """Uma série em texto, para a IA. Ela lê as contas prontas e não tira média de cabeça."""
    known = [p for p in series.points if p.value is not None]
    shown = ", ".join(f"{p.start:%d/%m} {p.text}" for p in known[-13:])
    if series.form is ChartForm.line and known:
        guess = " (com estimativa)" if known[-1].estimated else ""
        shown = f"{known[0].end:%d/%m/%Y} {known[0].text}; hoje {known[-1].text}{guess}"
    return f"- {series.title}: {shown}. {' '.join(series.notes)}".rstrip()


class EvolutionModule(Module):
    name = "evolucao"

    @action(
        "ver",
        "Como a pessoa evoluiu em meses: investimentos, reserva, cada hábito, tarefas e estudos."
        " Para “tenho estudado mais?” e “meus investimentos cresceram?”",
        args=PeriodArgs,
        result=Evolution,
        needs_ok=False,
        reads=True,
    )
    def ver(self, ctx: Context, args: PeriodArgs) -> Response[Evolution]:
        data = evolution(ctx, args.period)
        if not data.series:
            return Response.success("Ainda não há registros para comparar no tempo.", data)
        by = "mês" if args.period is Period.year else "semana"
        lines = [f"De {data.start:%d/%m/%Y} até hoje, por {by} (o último ainda não acabou):"]
        lines += [_line(series) for series in data.series]
        return Response.success("\n".join(lines), data)
