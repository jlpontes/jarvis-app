"""Formas de dados das sugestões."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Suggestion(BaseModel):
    """Algo que o Jarvis percebeu. Nada acontece antes do toque."""

    key: str
    title: str
    detail: str
    accept: str  # o texto do botão
    link: str | None  # a tela que o botão abre


class SuggestionResult(BaseModel):
    left: list[Suggestion]
    can_undo: bool


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class KeyArgs(_Args):
    key: Annotated[str, Field(title="Sugestão", min_length=1, max_length=300)]


class DismissArgs(KeyArgs):
    forever: Annotated[bool, Field(title="Não sugerir mais")] = False
