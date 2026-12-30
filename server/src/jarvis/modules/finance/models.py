"""Formas de dados do módulo de finanças: o lançamento e os argumentos de cada ação."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)

from jarvis.modules.finance.money import parse_amount


class Kind(StrEnum):
    expense = "expense"  # gasto
    income = "income"  # receita


_KIND_ALIASES = {
    "gasto": "expense",
    "despesa": "expense",
    "receita": "income",
    "entrada": "income",
}

# Sugestões iniciais; a pessoa pode usar qualquer outra categoria.
STARTER_CATEGORIES = [
    "alimentação",
    "mercado",
    "transporte",
    "moradia",
    "contas",
    "saúde",
    "lazer",
    "educação",
    "compras",
    "salário",
    "outros",
]
DEFAULT_CATEGORY = "outros"


def _kind_alias(value: object) -> object:
    if isinstance(value, str):
        key = value.strip().lower()
        return _KIND_ALIASES.get(key, key)
    return value


def _lower(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


def _parse_id(value: object) -> object:
    """Aceita 3 e "#3", como nas tarefas."""
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    if isinstance(value, str):
        text = value.strip().removeprefix("#")
        if text.isascii() and text.isdigit() and int(text) > 0:
            return int(text)
    raise ValueError(f"Id inválido: '{value}'. Use um número, ex.: 3 ou #3.")


Amount = Annotated[
    Decimal,
    BeforeValidator(parse_amount),
    Field(title="Valor", description="Valor em reais, ex.: 32.50"),
]
KindIn = Annotated[
    Kind, BeforeValidator(_kind_alias), Field(title="Tipo", description="expense=gasto")
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(title="Descrição"),
]
Category = Annotated[
    str,
    BeforeValidator(_lower),
    StringConstraints(min_length=1, max_length=40),
    Field(title="Categoria"),
]
# Vazia: o Jarvis escolhe, pela última vez no mesmo lugar ou pelo nome.
CategoryOrGuess = Annotated[
    Category | None,
    Field(title="Categoria", description="Vazio = o Jarvis escolhe pelo nome do lugar"),
]


def _month_of_day(value: object) -> object:
    """Um dia inteiro ("2026-12-31") já diz de que mês é. Alguns modelos de IA mandam assim."""
    if isinstance(value, str) and len(value) == len("2026-12-31"):
        try:
            return f"{date.fromisoformat(value):%Y-%m}"
        except ValueError:
            return value
    return value


Month = Annotated[
    str | None,
    Field(title="Mês", description="AAAA-MM; vazio = mês atual"),
    BeforeValidator(_month_of_day),
    StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
]
# Apelidos: dentro das classes, o campo `date` esconderia o tipo `date`.
OptionalDay = Annotated[date | None, Field(title="Data")]
DayOrToday = Annotated[date | None, Field(title="Data", description="Vazio = hoje")]
TransactionId = Annotated[int, BeforeValidator(_parse_id), Field(title="Id", gt=0)]


class Transaction(BaseModel):
    id: int
    kind: Kind
    amount_cents: int
    description: str
    category: str
    date: date
    created_at: datetime  # UTC


class CategoryTotal(BaseModel):
    category: str
    total_cents: int


class MonthSummary(BaseModel):
    month: str
    income_cents: int
    expense_cents: int
    balance_cents: int
    categories: list[CategoryTotal]  # só gastos, do maior para o menor


class MonthTotal(BaseModel):
    month: str
    total_cents: int


class PlaceTotal(BaseModel):
    name: str
    count: int
    total_cents: int


class Found(BaseModel):
    """O que foi gasto (ou recebido) com algo, em um ou vários meses."""

    text: str | None
    category: str | None  # o texto é o nome de uma categoria: só ela conta
    kind: Kind
    start: str  # AAAA-MM
    end: str
    total_cents: int
    count: int
    refunds_cents: int  # estornos do cartão, que não saem do total
    average_cents: int | None  # por mês completo; None = menos de dois
    months: list[MonthTotal]  # todos os do período, inclusive os vazios
    places: list[PlaceTotal]  # os que mais somam
    biggest: Transaction | None
    items: list[Transaction]  # os mais novos primeiro, até 100


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddTransactionArgs(_Args):
    description: Description
    amount: Amount
    kind: KindIn = Kind.expense
    category: CategoryOrGuess = None
    date: DayOrToday = None


class MonthArgs(_Args):
    month: Month = None


class FindArgs(_Args):
    text: Annotated[
        str | None,
        Field(
            title="O quê",
            description="Lugar, palavra ou categoria: iFood, farmácia, lazer. Vazio = tudo",
            max_length=100,
        ),
    ] = None
    start: Annotated[
        Month, Field(title="De", description="Primeiro mês, AAAA-MM. Vazio = 12 meses atrás")
    ] = None
    end: Annotated[
        Month, Field(title="Até", description="Último mês, AAAA-MM. Vazio = o atual")
    ] = None
    kind: KindIn = Kind.expense


class NoArgs(_Args):
    pass


class TransactionIdArgs(_Args):
    id: TransactionId


class EditTransactionArgs(_Args):
    """Só os campos enviados mudam."""

    id: TransactionId
    description: Annotated[Description | None, Field(title="Descrição")] = None
    amount: Annotated[Amount | None, Field(title="Valor")] = None
    kind: Annotated[KindIn | None, Field(title="Tipo")] = None
    category: Annotated[Category | None, Field(title="Categoria")] = None
    date: OptionalDay = None
