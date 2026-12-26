"""Formas de dados do plano do dia."""

from datetime import date as Date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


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
