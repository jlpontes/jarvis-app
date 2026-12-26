"""Formas de dados da memória."""

from datetime import date as Date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Fact(BaseModel):
    id: int
    text: str
    date: Date  # quando foi guardado ou corrigido


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
    Field(title="O quê", description="Uma frase que faça sentido sozinha, ex.: a vaga é a 37"),
]


class KeepArgs(_Args):
    text: Text


class EditArgs(_Args):
    id: Annotated[int, Field(title="Id", gt=0)]
    text: Text


class IdArgs(_Args):
    id: Annotated[int, Field(title="Id", gt=0)]


class ListArgs(_Args):
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=200),
        Field(title="Procurar", description="Vazio = tudo"),
    ] = ""
