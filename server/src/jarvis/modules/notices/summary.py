"""O resumo do dia. Montado por código, sem IA: números e tarefas saem direto do banco."""

from datetime import timedelta

from jarvis.core.module import Context
from jarvis.core.text import WEEKDAYS
from jarvis.modules.agenda.module import event_line, events_between
from jarvis.modules.finance.models import Kind
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.notices.models import DaySummary
from jarvis.modules.planning.module import bill_line
from jarvis.modules.planning.plan import open_bills
from jarvis.modules.routine.plan import KEPT, day_plan
from jarvis.modules.tasks.models import Task, TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

_SHOWN = 3  # tarefas citadas pelo nome no aviso, que é curto


def build(ctx: Context) -> DaySummary:
    today = ctx.today
    tasks = TaskRepository(ctx.db).list(TaskFilter.today, today)
    money = TransactionRepository(ctx.db)
    month = f"{today:%Y-%m}"
    expense = money.total(month, Kind.expense)
    routine = day_plan(ctx, today)
    due_today = [t for t in tasks if t.due_date == today]
    return DaySummary(
        date=today,
        events=events_between(ctx, today, today),
        overdue=[t for t in tasks if t.due_date != today],
        # Com hora primeiro, na ordem do relógio; o resto na ordem da lista (prioridade).
        today=sorted(due_today, key=lambda t: t.due_time or "99:99"),
        mode=routine.mode_name if routine.items else None,
        habits=[
            i.title
            for i in routine.items
            if i.habit_id is not None and i.level not in KEPT and not i.optional
        ],
        bills=open_bills(ctx),
        spent_yesterday_cents=money.spent_on(today - timedelta(days=1)),
        month_expense_cents=expense,
        month_balance_cents=money.total(month, Kind.income) - expense,
    )


def _named(task: Task) -> str:
    return f"{task.due_time} {task.title}" if task.due_time else task.title


def short_text(summary: DaySummary) -> str:
    """Para o aviso na tela, que mostra poucas linhas."""
    parts: list[str] = []
    if summary.events:
        parts.append(f"Agenda: {', '.join(event_line(e)[:60] for e in summary.events[:_SHOWN])}.")
    if summary.today:
        names = ", ".join(_named(t)[:60] for t in summary.today[:_SHOWN])
        more = len(summary.today) - _SHOWN
        parts.append(f"Hoje: {names}{f' e mais {more}' if more > 0 else ''}.")
    elif not summary.events:
        parts.append("Nada marcado para hoje.")
    if late := len(summary.overdue):
        parts.append("1 tarefa atrasada." if late == 1 else f"{late} tarefas atrasadas.")
    if summary.mode:
        count = len(summary.habits)
        habits = "1 hábito" if count == 1 else f"{count} hábitos"
        parts.append(f"Modo {summary.mode}, {habits}.")
    if summary.bills:
        parts.append(f"A pagar: {', '.join(b.name for b in summary.bills[:_SHOWN])}.")
    if summary.spent_yesterday_cents:
        parts.append(f"Ontem: {format_brl(summary.spent_yesterday_cents)} em gastos.")
    return " ".join(parts)


def full_text(summary: DaySummary) -> str:
    lines = [f"Resumo de {WEEKDAYS[summary.date.weekday()]}, {summary.date:%d/%m}:"]
    if summary.events:
        lines.append("Agenda:")
        lines += [f"- {event_line(e)}" for e in summary.events]
    if summary.today:
        lines.append("Para hoje:")
        lines += [f"- {_named(t)}" for t in summary.today]
    else:
        lines.append("Nenhuma tarefa para hoje.")
    if summary.overdue:
        lines.append("Atrasadas:")
        lines += [f"- {t.title} ({t.due_date:%d/%m})" for t in summary.overdue]
    if summary.mode:
        habits = ", ".join(summary.habits) or "tudo feito"
        lines.append(f"Modo {summary.mode}. Hábitos em aberto: {habits}.")
    if summary.bills:
        lines.append("Contas a pagar:")
        lines += [f"- {bill_line(b)}" for b in summary.bills]
    lines.append(
        f"Gastos de ontem: {format_brl(summary.spent_yesterday_cents)}."
        f" No mês: {format_brl(summary.month_expense_cents)},"
        f" saldo {format_brl(summary.month_balance_cents)}."
    )
    return "\n".join(lines)
