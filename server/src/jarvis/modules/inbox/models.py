"""Formas de dados da pasta de entrada."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class InboxFile(BaseModel):
    name: str
    size_bytes: int
    arrived_at: datetime


class InboxContent(BaseModel):
    name: str
    content: str  # base64


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class FileArgs(_Args):
    name: Annotated[str, Field(title="Arquivo", min_length=1, max_length=255)]
