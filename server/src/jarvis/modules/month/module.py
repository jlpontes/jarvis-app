"""Módulo "mes": como foi um mês inteiro, do dinheiro à rotina. Não grava nada."""

from collections.abc import Iterator

from jarvis.core.command import Response
from jarvis.core.dates import MONTHS
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.modules.finance.money import format_brl
from jarvis.modules.month.models import MonthReport, ReportArgs
from jarvis.modules.month.report import month_report
from jarvis.modules.planning.plan import month_of, shift
from jarvis.modules.suggestions.offers import Offer

JUST_CLOSED = 7  # até este dia, "meu mês" é o que acabou


def month_name(month: str) -> str:
    return f"{MONTHS[int(month[5:]) - 1]} de {month[:4]}"


def closed(ctx: Context) -> str | None:
    """O mês que acabou de fechar, nos primeiros dias do seguinte."""
    return shift(month_of(ctx.today), -1) if ctx.today.day <= JUST_CLOSED else None


def month_closed(ctx: Context) -> Iterator[Offer]:
    """Para as sugestões de Hoje: o mês virou, e vale olhar como foi."""
    month = closed(ctx)
    if month is None or (report := month_report(ctx, month)).empty:
        return
    left = report.income_cents - report.expense_cents
    parts = [
        f"sobraram {format_brl(left)}" if report.income_cents and left > 0 else None,
        f"{report.workouts} treinos" if report.workouts > 1 else None,
        f"{report.north_minutes // 60}h no Norte" if report.north_minutes >= 60 else None,
        f"{report.tasks_done} tarefas concluídas" if report.tasks_done > 1 else None,
    ]
    said = ", ".join(filter(None, parts))
    name = MONTHS[int(month[5:]) - 1].capitalize()
    yield Offer(
        key=f"month:{month}",
        title=f"{name} fechou",
        detail=f"{said[0].upper()}{said[1:]}. Veja o mês numa página."
        if said
        else "Veja como foi o mês, numa página.",
        accept="Ver o mês",
        link=f"/mes?mes={month}",
        again=365,
    )


def _hours(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02}" if minutes % 60 else f"{minutes // 60}h"


def _money_lines(data: MonthReport) -> Iterator[str]:
    if data.income_cents or data.expense_cents:
        left = data.income_cents - data.expense_cents
        text = f"Entrou {format_brl(data.income_cents)}, saiu {format_brl(data.expense_cents)}"
        if data.income_cents and left >= 0:
            text += f": sobraram {format_brl(left)} ({data.saved_percent}% do que entrou)"
        elif data.income_cents:
            text += f": {format_brl(-left)} a mais do que entrou"
        yield f"{text}."
    if data.usual_expense_cents is not None:
        gap = data.expense_cents - data.usual_expense_cents
        yield (
            f"Gastos: {format_brl(abs(gap))} {'acima' if gap > 0 else 'abaixo'} do normal,"
            f" que é {format_brl(data.usual_expense_cents)}."
        )
    if data.categories:
        yield "Maiores categorias: " + "; ".join(
            f"{c.category} {format_brl(c.total_cents)}"
            + (f" (normal {format_brl(c.usual_cents)})" if c.usual_cents is not None else "")
            for c in data.categories[:4]
        )
    if data.places:
        yield "Onde mais foi, fora as contas fixas: " + "; ".join(
            f"{p.name} {format_brl(p.total_cents)} em {p.count}x" for p in data.places[:3]
        )
    if data.fees_cents:
        yield f"Juros e multas: {format_brl(data.fees_cents)}."
    if data.invested_cents or data.company_cents or data.earned_cents:
        yield (
            f"Investido: {format_brl(data.invested_cents)}, mais"
            f" {format_brl(data.company_cents)} da empresa. Rendimento estimado:"
            f" {format_brl(data.earned_cents)}."
        )


def _life_lines(data: MonthReport) -> Iterator[str]:
    if data.habits:
        yield "Hábitos: " + "; ".join(
            f"{h.name} {h.days} {'dia' if h.days == 1 else 'dias'}"
            + (f" (no anterior, {h.before})" if h.before is not None and not data.partial else "")
            for h in data.habits
        )
    if data.north_minutes:
        yield f"Norte: {_hours(data.north_minutes)}."
    counted = [
        (data.workouts, "treinos"),
        (data.tasks_done, "tarefas concluídas"),
        (data.learnings, "aprendizados"),
        (data.diary_days, "dias no diário"),
    ]
    if any(count for count, _ in counted):
        yield ", ".join(f"{count} {name}" for count, name in counted if count) + "."


def report_text(data: MonthReport) -> str:
    name = month_name(data.month)
    if data.empty:
        return f"Nada anotado em {name}."
    head = f"{name.capitalize()}{', até agora' if data.partial else ''}."
    return "\n".join([head, *_money_lines(data), *_life_lines(data)])


class MonthModule(Module):
    name = "mes"

    @action(
        "resumo",
        "Como foi um MÊS inteiro, de tudo: dinheiro, hábitos, treinos, tarefas e investimentos."
        " Para “como foi meu mês?” e “fecha o mês”. Só de gastos, use financas_resumo",
        args=ReportArgs,
        result=MonthReport,
        text_arg="month",
        needs_ok=False,
        reads=True,
    )
    def resumo(self, ctx: Context, args: ReportArgs) -> Response[MonthReport]:
        month = args.month or closed(ctx) or month_of(ctx.today)
        if month > month_of(ctx.today):
            raise JarvisError("Esse mês ainda não chegou.")
        data = month_report(ctx, month)
        return Response.success(report_text(data), data)
