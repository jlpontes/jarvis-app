"""Formas de dados dos investimentos. O que é estimado vem sempre marcado."""

import re
from datetime import date as Date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from jarvis.modules.finance.models import Amount, DayOrToday
from jarvis.modules.finance.money import parse_amount


class InvestmentKind(StrEnum):
    cdi = "cdi"  # rende uma parte do CDI
    fixed = "fixed"  # taxa fixa por ano
    pension = "pension"  # previdência
    other = "other"  # fundo, ações: sem taxa combinada


class MoveKind(StrEnum):
    own = "own"
    company = "company"
    withdraw = "withdraw"
    balance = "balance"


class Move(BaseModel):
    id: int | None  # None = aporte automático
    date: Date
    kind: MoveKind
    amount_cents: int


class Plan(BaseModel):
    from_date: Date
    own_cents: int
    company_cents: int
    day: int


class Projection(BaseModel):
    """PROJEÇÃO, se a taxa de hoje e os aportes continuarem iguais. Sem descontar imposto."""

    years: int
    total_cents: int
    put_cents: int  # o de hoje mais o que ainda seria aportado


class Investment(BaseModel):
    id: int
    name: str
    kind: InvestmentKind
    rate: int | None  # centésimos de por cento
    taxed: bool
    note: str
    plan: Plan | None  # o aporte automático que vale hoje
    value_cents: int
    estimated: bool  # parte do valor é estimativa, desde o último saldo informado
    has_estimate: bool  # False: falta taxa, e o valor fica parado até o próximo saldo
    confirmed_cents: int | None
    confirmed_date: Date | None
    own_cents: int  # o que a pessoa pôs, somando tudo
    company_cents: int
    withdrawn_cents: int
    earned_cents: int  # rendimento até hoje
    net_cents: int | None  # sem o imposto de quem resgatasse hoje; None = não calculo
    real_rate: int | None  # quanto do CDI rendeu DE VERDADE, entre os saldos informados
    moves: list[Move]  # os últimos, do mais novo para o mais antigo


class Portfolio(BaseModel):
    investments: list[Investment]
    total_cents: int
    pension_cents: int  # dentro do total
    own_cents: int
    company_cents: int
    withdrawn_cents: int
    earned_cents: int
    monthly_own_cents: int
    monthly_company_cents: int
    cdi: int | None  # por ano, em centésimos de por cento
    cdi_date: Date | None
    projections: list[Projection]


class YieldItem(BaseModel):
    """Os juros de um investimento na taxa de HOJE. Taxas por ano, em centésimos de por cento."""

    id: int
    name: str
    kind: InvestmentKind
    taxed: bool
    yearly: int | None  # None = falta a taxa
    yearly_net: int | None  # sem o imposto de quem espera 2 anos; None = não calculo
    above_inflation: int | None  # o ganho real, com o imposto quando ele é conhecido
    month_cents: int | None  # quanto rende num mês, antes do imposto
    year_gap_cents: int | None  # a mais (ou a menos) por ano que 100% do CDI


class YieldMonth(BaseModel):
    month: str
    earned_cents: int


class YieldReport(BaseModel):
    items: list[YieldItem]
    month_cents: int  # ESTIMATIVA, somando os que têm taxa
    months: list[YieldMonth]  # quanto rendeu em cada mês, do mais antigo para o atual
    cdi: int | None
    inflation: int | None  # IPCA dos últimos 12 meses
    inflation_month: str | None


_PERCENT = re.compile(
    r"\s*(\d{1,4}(?:[.,]\d{1,2})?)\s*%?\s*(?:do cdi|a\.?\s?a\.?|ao ano)?\s*", re.I
)


def _percent(value: object) -> object:
    """110, "110%", "12,5% a.a." → 110 ou 12.5, por cento."""
    text = str(value) if isinstance(value, int | float | str | Decimal) else ""
    match = _PERCENT.fullmatch(text)
    if isinstance(value, bool) or match is None:
        raise ValueError(f"Taxa inválida: '{value}'. Use algo como 110 ou 12,5.")
    return Decimal(match[1].replace(",", "."))


def _money_or_zero(value: object) -> object:
    is_zero = str(value).strip() in {"0", "0.0", "0,00", "0.00"}
    return Decimal(0) if is_zero else parse_amount(value)


PERCENT = "por cento"  # marca o campo: no cartão da IA, 5 aparece como 5%, e não como R$ 5,00
Percent = Annotated[
    Decimal,
    BeforeValidator(_percent, json_schema_input_type=float | str),
    Field(gt=0, le=1000),
    PERCENT,
]
MoneyOrZero = Annotated[
    Decimal, BeforeValidator(_money_or_zero, json_schema_input_type=float | str)
]
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
    Field(title="Nome do investimento"),
]
Which = Annotated[
    str, Field(title="Investimento", description="Nome ou número", min_length=1, max_length=80)
]
InvestmentId = Annotated[int, Field(title="Id", gt=0)]
Rate = Annotated[
    Percent | None,
    Field(title="Taxa", description="cdi: % do CDI, ex.: 110. fixed: % por ano, ex.: 12.5"),
]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class _Terms(_Args):
    name: Name
    kind: Annotated[
        InvestmentKind, Field(title="Tipo", description="pension=previdência, other=sem taxa")
    ] = InvestmentKind.cdi
    rate: Rate = None
    taxed: Annotated[bool, Field(title="Paga imposto", description="LCI e LCA: false")] = True
    note: Annotated[str, Field(title="Observação", max_length=300)] = ""

    @model_validator(mode="after")
    def _needs_rate(self) -> Self:
        if self.rate is None and self.kind in (InvestmentKind.cdi, InvestmentKind.fixed):
            raise ValueError("Falta a taxa: quantos % do CDI, ou quantos % por ano.")
        return self


class NewInvestmentArgs(_Terms):
    balance: Annotated[MoneyOrZero, Field(title="Saldo de hoje", description="Em reais")]
    invested: Annotated[
        MoneyOrZero | None,
        Field(title="Quanto já foi aplicado", description="Só se a pessoa disser"),
    ] = None


class EditInvestmentArgs(_Terms):
    id: InvestmentId


class InvestmentMoveArgs(_Args):
    investment: Which
    amount: Amount
    kind: Annotated[MoveKind, Field(title="Tipo", description="own=coloquei, withdraw=retirei")] = (
        MoveKind.own
    )
    date: DayOrToday = None

    @model_validator(mode="after")
    def _not_a_balance(self) -> Self:
        if self.kind is MoveKind.balance:
            raise ValueError("Para informar o saldo, use atualizar.")
        return self


class InvestmentUpdateArgs(_Args):
    """O número de verdade: o saldo de agora ou quanto rendeu desde o último."""

    investment: Which
    balance: Annotated[MoneyOrZero | None, Field(title="Saldo atual")] = None
    earned: Annotated[Amount | None, Field(title="Quanto rendeu desde o último saldo")] = None
    date: DayOrToday = None

    @model_validator(mode="after")
    def _one_of_them(self) -> Self:
        if (self.balance is None) == (self.earned is None):
            raise ValueError("Diga o saldo atual ou quanto rendeu, um dos dois.")
        return self


class InvestmentPlanArgs(_Args):
    id: InvestmentId
    own: Annotated[MoneyOrZero, Field(title="Meu aporte por mês")]
    company: Annotated[MoneyOrZero, Field(title="Aporte da empresa por mês")] = Decimal(0)
    day: Annotated[int, Field(title="Dia do mês", ge=1, le=31)]


class MonthlyArgs(_Args):
    investment: Which
    own: Annotated[MoneyOrZero, Field(title="Meu aporte por mês", description="Em reais")]
    company: Annotated[
        MoneyOrZero | None,
        Field(title="Aporte da empresa por mês", description="Em reais. Vazio = não muda"),
    ] = None
    day: Annotated[int, Field(title="Dia do mês", ge=1, le=31)]


class CorrectMoveArgs(_Args):
    investment: Which
    amount: Annotated[Amount, Field(title="Valor certo")]
    move: Annotated[int | None, Field(title="Movimento", description="Não preencha", gt=0)] = None


class RemoveMoveArgs(_Args):
    id: Annotated[int, Field(title="Id do movimento", gt=0)]


class InvestmentIdArgs(_Args):
    id: InvestmentId


class CdiArgs(_Args):
    rate: Annotated[Percent, Field(title="CDI por ano")]
