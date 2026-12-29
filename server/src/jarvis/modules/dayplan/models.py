"""Formas de dados do plano do dia."""

from datetime import date as Date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from jarvis.modules.tasks.models import DueDate, DueTime


class SlotKind(StrEnum):
    event = "event"
    routine = "routine"  # um horário fixo da rotina
    habit = "habit"
    task = "task"


class Slot(BaseModel):
    start: str  # "HH:MM"
    end: str
    title: str
    note: str | None
    kind: SlotKind
    id: int | None  # da tarefa ou do hábito
    proposed: bool  # True = o Jarvis encaixou; False = já tinha hora


class DayProposal(BaseModel):
    """Só uma proposta: nada é marcado."""

    date: Date
    slots: list[Slot]
    left: list[str]  # o que não coube


class PlanArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: Annotated[Date | None, Field(title="Dia", description="Vazio = hoje")] = None


Clock = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class MarkSlot(BaseModel):
    """Um pedaço do plano, como a pessoa o viu."""

    model_config = ConfigDict(extra="forbid")

    kind: SlotKind
    id: Annotated[int, Field(gt=0, description="Da tarefa ou do hábito")]
    title: Annotated[str, Field(min_length=1, max_length=200)]
    start: Clock
    end: Clock


class MarkArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: Annotated[Date, Field(title="Dia")]
    slots: Annotated[list[MarkSlot], Field(min_length=1, max_length=50)]


class TaskBefore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    due_date: DueDate
    due_time: DueTime


class UnmarkArgs(BaseModel):
    """Como desfazer um plano marcado."""

    model_config = ConfigDict(extra="forbid")

    tasks: list[TaskBefore]
    events: list[int]


class Marked(BaseModel):
    marked: list[str]
    skipped: list[str]  # já feito, apagado, com outra hora, ou a hora passou
    undo: UnmarkArgs
