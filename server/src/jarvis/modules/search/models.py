"""Formas de dados da busca."""

from datetime import date as Date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class HitKind(StrEnum):
    task = "task"
    event = "event"
    money = "money"
    note = "note"
    fact = "fact"  # algo guardado na memória
    day = "day"  # a linha do diário de um dia
    goal = "goal"
    week = "week"  # a revisão de uma semana


class Hit(BaseModel):
    """Um achado, com o que a tela precisa para mostrar e abrir."""

    kind: HitKind
    id: int | None  # None: um dia, uma semana ou um evento de calendário assinado
    title: str
    detail: str | None = None
    date: Date | None = None
    time: str | None = None
    amount_cents: int | None = None  # negativo = gasto
    done: bool = False


class FindArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
        Field(title="Texto"),
    ]
