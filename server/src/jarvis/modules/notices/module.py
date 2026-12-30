"""Módulo "avisos": avisa na hora marcada das tarefas e manda o resumo do dia.

`deliver_due` é chamado de tempos em tempos pela API (api/notice_loop.py). Primeiro grava o aviso
no banco, com uma chave única, e só depois mostra na tela: reiniciar no meio não repete nem perde.
"""

import logging
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.modules.agenda.module import event_line, events_between
from jarvis.modules.notices import migrations, summary
from jarvis.modules.notices.models import (
    DaySummary,
    NoArgs,
    Notice,
    NoticeSettings,
    SettingsArgs,
)
from jarvis.modules.notices.repository import NoticeRepository
from jarvis.modules.review.module import SUNDAY, waiting_review
from jarvis.modules.review.repository import ReviewRepository
from jarvis.modules.routine.plan import day_plan
from jarvis.modules.tasks.repository import TaskRepository

log = logging.getLogger(__name__)

# Mostra (título, texto) na tela ou lança JarvisError.
type Notify = Callable[[str, str], None]
type Due = tuple[str, str, str]  # (chave, título, texto)
type Source = Callable[[Context], Iterable[Due]]

# O Mac pode estar dormindo na hora certa. Ao acordar, ainda vale avisar dentro destes prazos.
TASK_GRACE = timedelta(hours=12)
SUMMARY_GRACE = timedelta(hours=10)
RITUAL_GRACE = timedelta(hours=4)
EVENT_LEAD = timedelta(minutes=15)  # o aviso de um compromisso chega antes dele
LATE = timedelta(minutes=5)  # a partir daqui o aviso diz para que horas era
RETRY_FOR = timedelta(hours=1)
MAX_ATTEMPTS = 3
KEEP = timedelta(days=30)


def _moment(day: date, clock: str, ctx: Context) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), ctx.tz).astimezone(UTC)


def _settings_text(settings: NoticeSettings) -> str:
    summary_time = settings.summary_time
    parts = [f"Resumo do dia às {summary_time}." if summary_time else "Resumo do dia desligado."]
    if settings.evening_time:
        parts.append(f"Fechar o dia às {settings.evening_time}.")
    if settings.review_time:
        parts.append(f"Revisão de domingo às {settings.review_time}.")
    return " ".join(parts)


def _evening_text(ctx: Context) -> str | None:
    """None quando não há nada a fechar. É um convite, não uma cobrança."""
    plan = day_plan(ctx, ctx.today)
    if plan.kept < plan.expected:
        return f"{plan.kept} de {plan.expected} hábitos hoje. Falta registrar algum?"
    if ReviewRepository(ctx.db).note(ctx.today) is None:
        return "Dia completo. Quer guardar uma linha sobre hoje?" if plan.expected else None
    return None


class NoticesModule(Module):
    name = "avisos"

    def __init__(self, notify: Notify, more: Sequence[Source] = ()) -> None:
        """`more`: avisos que nascem em outros módulos."""
        self._notify = notify
        self._more = more

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        return _settings_text(NoticeRepository(ctx.db).settings())

    # --- Na hora certa ---

    def _due(self, ctx: Context) -> list[Due]:
        """Tudo que já deveria ter sido avisado. Um erro num tipo de aviso não cala os outros."""
        found: list[Due] = []
        for source in (*self._more, self._tasks, self._events, self._rituals):
            try:
                found += source(ctx)
            except Exception:
                log.exception("Falha ao preparar avisos: %s", source)
        return found

    def _tasks(self, ctx: Context) -> Iterator[Due]:
        now = ctx.now.astimezone(UTC)
        waiting = TaskRepository(ctx.db).with_time(ctx.today - timedelta(days=1), ctx.today)
        for task, chosen_at in waiting:
            assert task.due_date is not None and task.due_time is not None
            at = _moment(task.due_date, task.due_time, ctx)
            # Uma hora que já tinha passado quando foi escolhida não é um aviso perdido.
            if at <= now <= at + TASK_GRACE and chosen_at <= at:
                late = f" (era às {task.due_time})" if now - at > LATE else ""
                key = f"task:{task.id}:{task.due_date.isoformat()}T{task.due_time}"
                yield key, f"Lembrete das {task.due_time}", task.title[:300] + late

    def _events(self, ctx: Context) -> Iterator[Due]:
        now = ctx.now.astimezone(UTC)
        # Até amanhã: o de 00:05 avisa antes da meia-noite.
        for event in events_between(ctx, ctx.today, ctx.today + timedelta(days=1)):
            if event.start_time is None:
                continue
            at = _moment(event.date, event.start_time, ctx)
            if at - EVENT_LEAD <= now < at:
                key = f"event:{event.key}T{event.start_time}"
                yield key, f"Às {event.start_time}", event_line(event, raw=True)[:300]

    def _rituals(self, ctx: Context) -> Iterator[Due]:
        settings = NoticeRepository(ctx.db).settings()
        if key := self._arrived(ctx, "summary", settings.summary_time, SUMMARY_GRACE):
            yield key, "Resumo do dia", summary.short_text(summary.build(ctx))
        if (key := self._arrived(ctx, "evening", settings.evening_time, RITUAL_GRACE)) and (
            text := _evening_text(ctx)
        ):
            yield key, "Fechar o dia", text
        if (
            ctx.today.weekday() == SUNDAY
            and (key := self._arrived(ctx, "review", settings.review_time, RITUAL_GRACE))
            and waiting_review(ctx)
        ):
            yield key, "Revisão da semana", "20 minutos para fechar esta semana e abrir a próxima."

    @staticmethod
    def _arrived(ctx: Context, kind: str, clock: str | None, grace: timedelta) -> str | None:
        """A chave do aviso diário, se está na hora dele e ele ainda não saiu hoje."""
        if clock is None:
            return None
        at = _moment(ctx.today, clock, ctx)
        key = f"{kind}:{ctx.today.isoformat()}"
        on_time = at <= ctx.now.astimezone(UTC) <= at + grace
        return key if on_time and not NoticeRepository(ctx.db).exists(key) else None

    def deliver_due(self, ctx: Context) -> int:
        """Grava e mostra os avisos que chegaram na hora. Devolve quantos apareceram na tela."""
        repo = NoticeRepository(ctx.db)
        for key, title, text in self._due(ctx):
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
        "Mostra a que horas chegam o resumo do dia e os outros avisos",
        args=NoArgs,
        result=NoticeSettings,
        needs_ok=False,
        reads=True,
    )
    def configuracao(self, ctx: Context, args: NoArgs) -> Response[NoticeSettings]:
        settings = NoticeRepository(ctx.db).settings()
        return Response.success(_settings_text(settings), settings)

    @action(
        "configurar",
        "Liga ou muda a hora (HH:MM) do resumo diário, de fechar o dia ou da revisão de domingo",
        args=SettingsArgs,
        result=NoticeSettings,
        text_arg="summary_time",
    )
    def configurar(self, ctx: Context, args: SettingsArgs) -> Response[NoticeSettings]:
        changes = args.model_dump(exclude_unset=True)
        if not changes:
            raise JarvisError("Diga qual hora mudar.")
        return self._save(ctx, changes)

    @staticmethod
    def _save(ctx: Context, changes: dict[str, Any]) -> Response[NoticeSettings]:
        repo = NoticeRepository(ctx.db)
        with ctx.db.transaction():
            settings = repo.settings().model_copy(update=changes)
            repo.save_settings(settings)
        return Response.success(_settings_text(settings), settings)

    @action(
        "desligar",
        "Desliga o resumo diário",
        args=NoArgs,
        result=NoticeSettings,
    )
    def desligar(self, ctx: Context, args: NoArgs) -> Response[NoticeSettings]:
        return self._save(ctx, {"summary_time": None})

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
