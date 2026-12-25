"""Módulo "avisos": avisa na hora marcada das tarefas e manda o resumo do dia.

`deliver_due` é chamado de tempos em tempos pela API (api/notice_loop.py). Primeiro grava o aviso
no banco, com uma chave única, e só depois mostra na tela: reiniciar no meio não repete nem perde.
"""

import logging
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.modules.notices import migrations, summary
from jarvis.modules.notices.models import (
    DaySummary,
    NoArgs,
    Notice,
    NoticeSettings,
    SettingsArgs,
)
from jarvis.modules.notices.repository import NoticeRepository
from jarvis.modules.tasks.repository import TaskRepository

log = logging.getLogger(__name__)

# Mostra (título, texto) na tela ou lança JarvisError.
type Notify = Callable[[str, str], None]

# O Mac pode estar dormindo na hora certa. Ao acordar, ainda vale avisar dentro destes prazos.
TASK_GRACE = timedelta(hours=12)
SUMMARY_GRACE = timedelta(hours=10)
LATE = timedelta(minutes=5)  # a partir daqui o aviso diz para que horas era
RETRY_FOR = timedelta(hours=1)
MAX_ATTEMPTS = 3
KEEP = timedelta(days=30)


def _moment(day: date, clock: str, ctx: Context) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), ctx.tz).astimezone(UTC)


def _settings_text(value: str | None) -> str:
    return f"Resumo do dia às {value}." if value else "Resumo do dia desligado."


class NoticesModule(Module):
    name = "avisos"

    def __init__(self, notify: Notify) -> None:
        self._notify = notify

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        return _settings_text(NoticeRepository(ctx.db).summary_time())

    # --- Na hora certa ---

    def _due(self, ctx: Context) -> Iterator[tuple[str, str, str]]:
        """(chave, título, texto) de tudo que já deveria ter sido avisado."""
        now = ctx.now.astimezone(UTC)
        for task in TaskRepository(ctx.db).with_time(ctx.today - timedelta(days=1), ctx.today):
            assert task.due_date is not None and task.due_time is not None
            at = _moment(task.due_date, task.due_time, ctx)
            # Tarefa criada depois da hora marcada não é um aviso perdido.
            if at <= now <= at + TASK_GRACE and task.created_at <= at:
                late = f" (era às {task.due_time})" if now - at > LATE else ""
                key = f"task:{task.id}:{task.due_date.isoformat()}T{task.due_time}"
                yield key, f"Lembrete das {task.due_time}", task.title[:300] + late

        clock = NoticeRepository(ctx.db).summary_time()
        if clock is not None:
            at = _moment(ctx.today, clock, ctx)
            key = f"summary:{ctx.today.isoformat()}"
            if at <= now <= at + SUMMARY_GRACE and not NoticeRepository(ctx.db).exists(key):
                yield key, "Resumo do dia", summary.short_text(summary.build(ctx))

    def deliver_due(self, ctx: Context) -> int:
        """Grava e mostra os avisos que chegaram na hora. Devolve quantos apareceram na tela."""
        repo = NoticeRepository(ctx.db)
        for key, title, text in list(self._due(ctx)):
            repo.create(key, title, text, ctx.now)
        sent = 0
        for notice in repo.unsent(ctx.now - RETRY_FOR, MAX_ATTEMPTS):
            repo.count_attempt(notice.id)
            try:
                self._notify(notice.title, notice.text)
            except JarvisError as exc:
                log.warning("Aviso %s não saiu: %s", notice.id, exc.message)
                continue
            repo.mark_sent(notice.id, ctx.now)
            sent += 1
        repo.forget_before(ctx.now - KEEP)
        return sent

    # --- Ações ---

    @action(
        "resumo",
        "Resumo do dia: tarefas de hoje, atrasadas, gastos de ontem e do mês",
        args=NoArgs,
        result=DaySummary,
        needs_ok=False,
        reads=True,
    )
    def resumo(self, ctx: Context, args: NoArgs) -> Response[DaySummary]:
        data = summary.build(ctx)
        return Response.success(summary.full_text(data), data)

    @action(
        "configuracao",
        "Mostra a que horas o resumo do dia chega",
        args=NoArgs,
        result=NoticeSettings,
        needs_ok=False,
        reads=True,
    )
    def configuracao(self, ctx: Context, args: NoArgs) -> Response[NoticeSettings]:
        value = NoticeRepository(ctx.db).summary_time()
        return Response.success(_settings_text(value), NoticeSettings(summary_time=value))

    @action(
        "configurar",
        "Liga o resumo diário, ou muda a hora em que ele chega (HH:MM)",
        args=SettingsArgs,
        result=NoticeSettings,
        text_arg="summary_time",
    )
    def configurar(self, ctx: Context, args: SettingsArgs) -> Response[NoticeSettings]:
        NoticeRepository(ctx.db).set_summary_time(args.summary_time)
        return Response.success(
            _settings_text(args.summary_time), NoticeSettings(summary_time=args.summary_time)
        )

    @action(
        "desligar",
        "Desliga o resumo diário",
        args=NoArgs,
        result=NoticeSettings,
    )
    def desligar(self, ctx: Context, args: NoArgs) -> Response[NoticeSettings]:
        NoticeRepository(ctx.db).set_summary_time(None)
        return Response.success(_settings_text(None), NoticeSettings(summary_time=None))

    @action(
        "listar",
        "Lista os últimos avisos",
        args=NoArgs,
        result=list[Notice],
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def listar(self, ctx: Context, args: NoArgs) -> Response[list[Notice]]:
        notices = NoticeRepository(ctx.db).recent(20)
        text = "\n".join(
            f"{n.created_at.astimezone(ctx.tz):%d/%m %H:%M} {n.title}: {n.text}" for n in notices
        )
        return Response.success(text or "Nenhum aviso ainda.", notices)

    @action(
        "testar",
        "Mostra um aviso de teste na tela",
        args=NoArgs,
        result=None,
        needs_ok=False,
        for_ai=False,
    )
    def testar(self, ctx: Context, args: NoArgs) -> Response[None]:
        self._notify("Jarvis", "Os avisos estão funcionando.")
        return Response.success("Aviso de teste enviado.", None)
