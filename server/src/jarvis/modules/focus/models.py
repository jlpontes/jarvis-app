"""Formas de dados do foco."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

SHORTEST, LONGEST = 5, 180


class Focus(BaseModel):
    """Um tempo reservado para uma coisa só."""

    id: int
    title: str
    habit_id: int | None  # None = não conta em nenhum hábito
    minutes: int
    started_at: datetime
    ends_at: datetime
    done: int | None  # minutos que valeram; None = em andamento


class FocusState(BaseModel):
    current: Focus | None


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class StartArgs(_Args):
    habit: Annotated[
        str | None,
        Field(title="Hábito", description="Nome do hábito que recebe os minutos, se houver um"),
    ] = None
    title: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, max_length=120),
        Field(title="No quê", description="O assunto, ex.: lista de cálculo"),
    ] = None
    minutes: Annotated[
        int | None,
        Field(title="Minutos", description="Vazio = o que falta para a meta", ge=5, le=180),
    ] = None
