"""O resumo do dia. Montado por código, sem IA: números e tarefas saem direto do banco."""

from datetime import timedelta

from jarvis.core.module import Context
from jarvis.modules.finance.models import Kind
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.notices.models import DaySummary
from jarvis.modules.tasks.models import Task, TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

_WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_SHOWN = 3  # tarefas citadas pelo nome no aviso, que é curto


def build(ctx: Context) -> DaySummary:
    today = ctx.today
    tasks = TaskRepository(ctx.db).list(TaskFilter.today, today)
    money = TransactionRepository(ctx.db)
    month = f"{today:%Y-%m}"
    expense = money.total(month, Kind.expense)
    due_today = [t for t in tasks if t.due_date == today]
    return DaySummary(
        date=today,
        overdue=[t for t in tasks if t.due_date != today],
        # Com hora primeiro, na ordem do relógio; o resto na ordem da lista (prioridade).
        today=sorted(due_today, key=lambda t: t.due_time or "99:99"),
        spent_yesterday_cents=money.spent_on(today - timedelta(days=1)),
        month_expense_cents=expense,
        month_balance_cents=money.total(month, Kind.income) - expense,
    )


def _named(task: Task) -> str:
    return f"{task.due_time} {task.title}" if task.due_time else task.title


def short_text(summary: DaySummary) -> str:
    """Para o aviso na tela, que mostra poucas linhas."""
    parts: list[str] = []
    if summary.today:
        names = ", ".join(_named(t)[:60] for t in summary.today[:_SHOWN])
        more = len(summary.today) - _SHOWN
        parts.append(f"Hoje: {names}{f' e mais {more}' if more > 0 else ''}.")
    else:
        parts.append("Nada marcado para hoje.")
    if late := len(summary.overdue):
        parts.append("1 tarefa atrasada." if late == 1 else f"{late} tarefas atrasadas.")
    if summary.spent_yesterday_cents:
        parts.append(f"Ontem: {format_brl(summary.spent_yesterday_cents)} em gastos.")
    return " ".join(parts)


def full_text(summary: DaySummary) -> str:
    lines = [f"Resumo de {_WEEKDAYS[summary.date.weekday()]}, {summary.date:%d/%m}:"]
    if summary.today:
        lines.append("Para hoje:")
        lines += [f"- {_named(t)}" for t in summary.today]
    else:
        lines.append("Nada marcado para hoje.")
    if summary.overdue:
        lines.append("Atrasadas:")
        lines += [f"- {t.title} ({t.due_date:%d/%m})" for t in summary.overdue]
    lines.append(
        f"Gastos de ontem: {format_brl(summary.spent_yesterday_cents)}."
        f" No mês: {format_brl(summary.month_expense_cents)},"
        f" saldo {format_brl(summary.month_balance_cents)}."
    )
    return "\n".join(lines)
