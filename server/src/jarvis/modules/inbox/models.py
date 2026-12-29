"""Formas de dados da pasta de entrada."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from jarvis.modules.cards.models import Content


class InboxFile(BaseModel):
    name: str
    size_bytes: int
    arrived_at: datetime


class InboxContent(BaseModel):
    name: str
    content: str  # base64


class DocumentKind(StrEnum):
    payslip = "payslip"
    card = "card"
    account = "account"
    receipt = "receipt"
    scan = "scan"  # só imagem: a pessoa diz o que é
    locked = "locked"  # falta a senha


class Document(BaseModel):
    """O que é um PDF, já sem senha."""

    kind: DocumentKind
    content: str  # o PDF em base64; vazio enquanto falta a senha
    page: str  # a primeira página em PNG, base64


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class FileArgs(_Args):
    name: Annotated[str, Field(title="Arquivo", min_length=1, max_length=255)]


class DocumentArgs(_Args):
    content: Content
    password: Annotated[str | None, Field(title="Senha do PDF", max_length=100)] = None
