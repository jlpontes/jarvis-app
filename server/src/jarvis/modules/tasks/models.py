"""Formas de dados do módulo de tarefas: a Task e os argumentos de cada ação."""

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from jarvis.modules.tasks.repeat import parse_repeat


class Priority(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class TaskFilter(StrEnum):
    pending = "pending"  # pendentes
    all = "all"  # todas, inclusive concluídas
    today = "today"  # pendentes com prazo até hoje (atrasadas + hoje)


# Apelidos em português aceitos na entrada (CLI e caixa de captura). A saída é sempre em inglês.
_PRIORITY_ALIASES = {"baixa": "low", "media": "medium", "média": "medium", "alta": "high"}
_FILTER_ALIASES = {"pendentes": "pending", "todas": "all", "hoje": "today"}


def _alias(aliases: dict[str, str]) -> Any:
    def convert(value: object) -> object:
        if isinstance(value, str):
            key = value.strip().lower()
            return aliases.get(key, key)
        return value

    return BeforeValidator(convert)


def _parse_task_id(value: object) -> object:
    """Aceita 3 e "#3". Recusa "abc", "3abc", "-1", "0" (mesma regra do parse_id do C++)."""
    if isinstance(value, bool):
        raise ValueError(f"Id inválido: '{value}'. Use um número, ex.: 3 ou #3.")
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str):
        text = value.strip().removeprefix("#")
        if text.isascii() and text.isdigit() and int(text) > 0:
            return int(text)
    raise ValueError(f"Id inválido: '{value}'. Use um número, ex.: 3 ou #3.")


_TIME = re.compile(r"(\d{1,2})(?::(\d{2})|h(\d{2})?)", re.IGNORECASE)


def parse_time(value: object) -> object:
    """Aceita "15:00", "9:30", "15h" e "15h30"; guarda sempre "HH:MM"."""
    if value is None:
        return None
    match = _TIME.fullmatch(value.strip()) if isinstance(value, str) else None
    if match:
        hour, minute = int(match[1]), int(match[2] or match[3] or 0)
        if hour < 24 and minute < 60:
            return f"{hour:02}:{minute:02}"
    raise ValueError("Hora inválida. Use HH:MM, ex.: 15:00.")


def _repetition(value: object) -> object:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):
        parse_repeat(value, date.today())  # só confere: o dia de base é escolhido no módulo
        return " ".join(value.split())
    raise ValueError("Repetição inválida.")


TaskId = Annotated[int, BeforeValidator(_parse_task_id), Field(title="Id", gt=0)]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    Field(title="Título"),
]
PriorityIn = Annotated[Priority, _alias(_PRIORITY_ALIASES), Field(title="Prioridade")]
DueDate = Annotated[date | None, Field(title="Prazo")]
DueTime = Annotated[
    str | None,
    BeforeValidator(parse_time),
    Field(title="Hora", description="HH:MM. O Jarvis avisa nessa hora"),
]
Repetition = Annotated[
    str | None,
    BeforeValidator(_repetition),
    Field(
        title="Repetição",
        description="Só se a tarefa VOLTA: “toda segunda”, “todo dia útil”, “todo dia 5”,"
        " “a cada 10 dias”",
    ),
]


class Task(BaseModel):
    id: int
    title: str
    due_date: date | None
    due_time: str | None  # "HH:MM", no fuso da pessoa; só existe junto de due_date
    priority: Priority
    done: bool
    created_at: datetime  # UTC
    done_at: datetime | None  # UTC
    repeat: str | None  # "toda segunda"; ao concluir, nasce a próxima


class Understood(BaseModel):
    """O que o Jarvis entendeu de uma frase, para a pessoa conferir."""

    title: str
    due_date: date | None = None
    due_time: str | None = None
    repeat: str | None = None


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddTaskArgs(_Args):
    title: Title
    due_date: DueDate = None
    due_time: DueTime = None
    priority: PriorityIn = Priority.medium
    repeat: Repetition = None


class PhraseArgs(_Args):
    text: Annotated[Title, Field(title="Frase")]


class ListTasksArgs(_Args):
    filter: Annotated[TaskFilter, _alias(_FILTER_ALIASES), Field(title="Filtro")] = (
        TaskFilter.pending
    )


class TaskIdArgs(_Args):
    id: TaskId


class EditTaskArgs(_Args):
    """Só os campos enviados mudam. `due_date: null` apaga o prazo, a hora e a repetição."""

    id: TaskId
    # O rótulo (title=...) vai no campo: dentro de `X | None`, o do tipo se perde.
    title: Annotated[Title | None, Field(title="Título")] = None
    due_date: DueDate = None
    due_time: DueTime = None
    priority: Annotated[PriorityIn | None, Field(title="Prioridade")] = None
    repeat: Repetition = None
