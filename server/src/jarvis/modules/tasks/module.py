"""Módulo "tarefas": lista de afazeres guardada no SQLite (equivale a TasksModule do C++)."""

from datetime import date, timedelta
from typing import Any

from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.modules.tasks import migrations
from jarvis.modules.tasks.models import (
    AddTaskArgs,
    EditTaskArgs,
    ListTasksArgs,
    PhraseArgs,
    Priority,
    Task,
    TaskFilter,
    TaskIdArgs,
    Understood,
)
from jarvis.modules.tasks.phrase import understand
from jarvis.modules.tasks.repeat import Repeat, parse_repeat
from jarvis.modules.tasks.repository import TaskRepository

_IN_CONTEXT = 40  # tarefas que a IA vê sem precisar listar
_WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
_PRIORITY_LABEL = {Priority.low: "baixa", Priority.medium: "média", Priority.high: "alta"}


def _due_label(due: date, today: date) -> str:
    """Prazo em português: "hoje", "amanhã", "sex 20/11", "atrasada (15/11)"."""
    days = (due - today).days
    if days < 0:
        return f"atrasada ({due:%d/%m})"
    if days == 0:
        return "hoje"
    if days == 1:
        return "amanhã"
    label = f"{_WEEKDAYS[due.weekday()]} {due:%d/%m}"
    return label if days <= 7 else f"{due:%d/%m}" if due.year == today.year else f"{due:%d/%m/%Y}"


def _when(task: Task, today: date) -> str:
    """ "hoje", ou "hoje às 15:00" quando há hora marcada. Vazio sem prazo."""
    if task.due_date is None:
        return ""
    label = _due_label(task.due_date, today)
    return f"{label} às {task.due_time}" if task.due_time else label


def _line(task: Task, today: date) -> str:
    parts = [f"#{task.id} {'[x]' if task.done else '[ ]'} {task.title}"]
    if task.due_date and not task.done:
        parts.append(_when(task, today))
    if task.repeat and not task.done:
        parts.append(task.repeat)
    if task.priority is not Priority.medium:
        parts.append(_PRIORITY_LABEL[task.priority])
    return " · ".join(parts)


def _summary(task: Task, verb: str, today: date | None = None) -> str:
    """Com `today`, mostra também o prazo, para a pessoa conferir se foi entendida."""
    when = ", ".join(filter(None, [_when(task, today), task.repeat])) if today else ""
    due = f" ({when})" if when else ""
    return f"Tarefa #{task.id} {verb}: {task.title}{due}"


class TasksModule(Module):
    name = "tarefas"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)  # não faz nada se já estiver aplicada

    @staticmethod
    def _get(ctx: Context, task_id: int) -> Task:
        task = TaskRepository(ctx.db).find(task_id)
        if task is None:
            raise JarvisError(f"Tarefa #{task_id} não encontrada.")
        return task

    @staticmethod
    def _day_for(ctx: Context, due_time: str) -> date:
        """Hora sem dia: hoje, ou amanhã se a hora já passou."""
        later = due_time > f"{ctx.local_now:%H:%M}"
        return ctx.today if later else ctx.today + timedelta(days=1)

    def ai_context(self, ctx: Context) -> str | None:
        tasks = TaskRepository(ctx.db).list(TaskFilter.pending, ctx.today)[:_IN_CONTEXT]
        if not tasks:
            return "Nenhuma tarefa em aberto"
        return "Tarefas em aberto: " + "; ".join(
            f"#{t.id} {t.title}" + (f" ({_when(t, ctx.today)})" if t.due_date else "")
            for t in tasks
        )

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if action != "add":
            return None
        return lambda made: Command(module=self.name, action="remover", args={"id": made.id})

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        task = TaskRepository(ctx.db).find(int(str(undo.args["id"])))
        return task.model_dump(mode="json") if task else None

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, TaskIdArgs | EditTaskArgs):
            return _line(self._get(ctx, args.id), ctx.today)
        return None

    @action(
        "add",
        "Adiciona uma tarefa ou lembrete. Com due_time, o Jarvis avisa na hora",
        args=AddTaskArgs,
        result=Task,
        text_arg="title",
        needs_ok=False,
    )
    def add(self, ctx: Context, args: AddTaskArgs) -> Response[Task]:
        return self._add(ctx, args)

    def _add(self, ctx: Context, args: AddTaskArgs) -> Response[Task]:
        day = args.due_date
        repeat = parse_repeat(args.repeat, day or ctx.today) if args.repeat else None
        if day is None and (args.due_time or repeat):
            day = self._first_day(ctx, args.due_time, repeat)
        elif day and repeat:
            day = repeat.first(day)
        task = TaskRepository(ctx.db).add(
            args.title,
            day,
            args.priority,
            ctx.now,
            args.due_time,
            repeat.label if repeat else None,
        )
        return Response.success(_summary(task, "adicionada", ctx.today), task)

    def _first_day(self, ctx: Context, due_time: str | None, repeat: Repeat | None) -> date:
        start = self._day_for(ctx, due_time) if due_time else ctx.today
        return repeat.first(start) if repeat else start

    @action(
        "entender",
        "Mostra o que uma frase diz: título, dia, hora e repetição. Não grava nada",
        args=PhraseArgs,
        result=Understood,
        text_arg="text",
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def entender(self, ctx: Context, args: PhraseArgs) -> Response[Understood]:
        found = understand(args.text, ctx.local_now)
        if found.due_date is None and (found.due_time or found.repeat):
            repeat = parse_repeat(found.repeat, ctx.today) if found.repeat else None
            found.due_date = self._first_day(ctx, found.due_time, repeat)
        elif found.due_date and found.repeat:
            found.due_date = parse_repeat(found.repeat, found.due_date).first(found.due_date)
        return Response.success(found.title, found)

    @action(
        "anotar",
        "Adiciona uma tarefa a partir de uma frase, como “pagar o boleto sexta às 10h”",
        args=PhraseArgs,
        result=Task,
        text_arg="text",
        for_ai=False,
    )
    def anotar(self, ctx: Context, args: PhraseArgs) -> Response[Task]:
        found = understand(args.text, ctx.local_now)
        return self._add(ctx, AddTaskArgs(**found.model_dump()))

    @action(
        "listar",
        "Lista as tarefas: pendentes (padrão), todas, ou hoje (atrasadas e de hoje)",
        args=ListTasksArgs,
        result=list[Task],
        text_arg="filter",
        needs_ok=False,
        reads=True,
    )
    def listar(self, ctx: Context, args: ListTasksArgs) -> Response[list[Task]]:
        tasks = TaskRepository(ctx.db).list(args.filter, ctx.today)
        if not tasks:
            empty = {
                TaskFilter.pending: "Nenhuma tarefa pendente.",
                TaskFilter.all: "Nenhuma tarefa.",
                TaskFilter.today: "Nada atrasado nem para hoje.",
            }[args.filter]
            return Response.success(empty, [])
        return Response.success("\n".join(_line(t, ctx.today) for t in tasks), tasks)

    @action("feito", "Marca uma tarefa como concluída", args=TaskIdArgs, result=Task, text_arg="id")
    def feito(self, ctx: Context, args: TaskIdArgs) -> Response[Task]:
        task = self._get(ctx, args.id)
        if task.done:
            raise JarvisError(f"Tarefa #{task.id} já estava concluída.")
        repo = TaskRepository(ctx.db)
        text = _summary(task, "concluída")
        with ctx.db.transaction():
            repo.set_done(task.id, ctx.now)
            if task.repeat:
                day = parse_repeat(task.repeat, ctx.today).next(task.due_date, ctx.today)
                repo.add(
                    task.title, day, task.priority, ctx.now, task.due_time, task.repeat, task.id
                )
                text += f". A próxima é {_due_label(day, ctx.today)}"
        return Response.success(text, self._get(ctx, task.id))

    @action("reabrir", "Reabre uma tarefa concluída", args=TaskIdArgs, result=Task, text_arg="id")
    def reabrir(self, ctx: Context, args: TaskIdArgs) -> Response[Task]:
        task = self._get(ctx, args.id)
        if not task.done:
            raise JarvisError(f"Tarefa #{task.id} já está pendente.")
        repo = TaskRepository(ctx.db)
        with ctx.db.transaction():
            repo.set_done(task.id, None)
            following = repo.born_from(task.id)
            if following and not following.done:
                repo.remove(following.id)  # só uma cópia aberta por vez
            elif following:
                repo.set_repeat(task.id, None)  # a repetição já seguiu em frente sem esta
        return Response.success(_summary(task, "reaberta"), self._get(ctx, task.id))

    @action(
        "editar",
        "Muda título, prazo, hora, prioridade ou repetição de uma tarefa",
        args=EditTaskArgs,
        result=Task,
        text_arg="id",
    )
    def editar(self, ctx: Context, args: EditTaskArgs) -> Response[Task]:
        task = self._get(ctx, args.id)
        changed = args.model_fields_set - {"id"}
        if not changed:
            raise JarvisError("Nada para editar. Mande o que muda, como título ou prazo.")
        if "title" in changed and args.title is None:
            raise JarvisError("Título não pode ficar vazio.")
        if "priority" in changed and args.priority is None:
            raise JarvisError("Prioridade não pode ficar vazia. Use low, medium ou high.")
        day = args.due_date if "due_date" in changed else task.due_date
        at = args.due_time if "due_time" in changed else task.due_time
        if day is None and "due_time" in changed and at:
            if "due_date" in changed:
                raise JarvisError("Uma hora precisa de um dia. Mande também o prazo.")
            day = self._day_for(ctx, at)
        repeat = parse_repeat(args.repeat, day or ctx.today) if args.repeat else None
        if repeat and (day is None or "due_date" not in changed):
            fits = day is not None and repeat.first(day) == day
            day = day if fits else self._first_day(ctx, at, repeat)
            changed |= {"due_date"}
        if day is None:
            changed |= {"repeat"}  # sem dia não há o que repetir
        repo = TaskRepository(ctx.db)
        if "repeat" in changed:
            repo.set_repeat(task.id, repeat.label if repeat else None)
        repo.update(
            task.id,
            title=args.title,
            priority=args.priority,
            due_date=day,
            due_time=at if day else None,
            set_due=ctx.now if changed & {"due_date", "due_time"} else None,
        )
        updated = self._get(ctx, task.id)
        return Response.success(_summary(updated, "editada", ctx.today), updated)

    @action("remover", "Apaga uma tarefa", args=TaskIdArgs, result=Task, text_arg="id")
    def remover(self, ctx: Context, args: TaskIdArgs) -> Response[Task]:
        task = self._get(ctx, args.id)
        TaskRepository(ctx.db).remove(task.id)
        return Response.success(_summary(task, "removida"), task)
