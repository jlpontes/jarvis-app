"""Formas de dados do extrato da conta."""

from datetime import date as Date
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from jarvis.modules.cards.models import Content, FileName


class LineKind(StrEnum):
    counts = "counts"  # receita ou gasto de verdade
    card = "card"  # pagamento de fatura: as compras já vêm dela
    saved = "saved"  # aplicação ou resgate: o dinheiro só mudou de lugar
    own = "own"  # entre contas da própria pessoa, ou o que ela disse que não conta


class LineState(StrEnum):
    new = "new"
    known = "known"  # a pessoa já tinha lançado
    imported = "imported"  # veio num extrato anterior


class AccountLine(BaseModel):
    index: int  # a posição no arquivo
    date: Date
    title: str  # como veio no arquivo
    description: str  # como fica em Finanças
    amount_cents: int  # positivo entrou, negativo saiu
    kind: LineKind
    category: str
    state: LineState
    known_as: str | None = None  # o lançamento que já existia
    guessed: bool = False  # parece ter vindo com outro nome ou formato: a pessoa pode discordar


class AccountPreview(BaseModel):
    """O que o arquivo tem, antes de gravar qualquer coisa."""

    account: str
    first_day: Date
    last_day: Date
    lines: list[AccountLine]
    skipped: list[str]  # linhas com valor que não deu para entender


class AccountImport(BaseModel):
    id: int
    account: str
    first_day: Date
    last_day: Date
    imported_at: datetime
    income_cents: int
    expense_cents: int
    count: int


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class ReadAccountArgs(_Args):
    name: FileName
    content: Content


class ImportAccountArgs(ReadAccountArgs):
    account: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=40),
        Field(title="Conta"),
    ]
    flip: Annotated[
        list[int],
        Field(title="Linhas trocadas", description="As que contam ao contrário do sugerido"),
    ] = Field(default_factory=list[int], max_length=5000)
    apart: Annotated[
        list[int],
        Field(title="Linhas à parte", description="As que não são o lançamento reconhecido"),
    ] = Field(default_factory=list[int], max_length=5000)


class ImportIdArgs(_Args):
    id: Annotated[int, Field(title="Id", gt=0)]
