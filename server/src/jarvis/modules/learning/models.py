"""Formas de dados do diário de aprendizado."""

from datetime import date as Date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


class NoteKind(StrEnum):
    insight = "insight"  # algo que aprendi
    guide = "guide"  # passo a passo


class Note(BaseModel):
    id: int
    kind: NoteKind
    title: str
    body: str
    tags: list[str]
    date: Date
    next_recall: Date | None  # quando volta para ser relembrada


class Library(BaseModel):
    notes: list[Note]
    tags: list[str]  # todos os assuntos, do mais usado para o menos
    total: int


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _tags(value: object) -> object:
    """Aceita lista ou "jcl, SQL"."""
    parts = value.split(",") if isinstance(value, str) else value
    if not isinstance(parts, list):
        return parts
    names = [str(p).strip().lower().removeprefix("#") for p in parts]  # pyright: ignore[reportUnknownVariableType,reportUnknownArgumentType]
    return list(dict.fromkeys(n for n in names if n))


Tag = Annotated[str, StringConstraints(max_length=30, pattern=r"^[^,]+$")]
Tags = Annotated[
    list[Tag],
    BeforeValidator(_tags),
    Field(title="Assuntos", description="Ex.: sql, python", max_length=8),
]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=160),
    Field(title="Título", description="A ideia em uma frase"),
]
Body = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=20_000),
    Field(title="Detalhes"),
]
NoteId = Annotated[int, Field(title="Id", gt=0)]


class NoArgs(_Args):
    pass


class WriteArgs(_Args):
    title: Title
    body: Body = ""
    tags: Tags = []


class SaveArgs(WriteArgs):
    id: Annotated[int | None, Field(title="Id", gt=0)] = None
    kind: NoteKind = NoteKind.insight
    recall: Annotated[bool, Field(title="Trazer de volta de tempos em tempos")] = True
    checked: Annotated[
        bool, Field(title="A pessoa conferiu que não há dado da empresa nem segredo")
    ] = False


class SearchArgs(_Args):
    text: Annotated[
        str, Field(title="Palavras", description="Vazio = as mais novas", max_length=200)
    ] = ""
    tag: Annotated[str | None, Field(title="Assunto", max_length=30)] = None


class IdArgs(_Args):
    id: NoteId


class RecallArgs(IdArgs):
    remembered: Annotated[bool, Field(title="Lembrou")]
