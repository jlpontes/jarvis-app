"""Formas de dados do salário. Tudo é ESTIMATIVA, menos `actual_cents`."""

import re
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from jarvis.modules.finance.models import Amount, CategoryOrGuess, Month
from jarvis.modules.investments.models import MoneyOrZero, Percent
from jarvis.modules.planning.models import Day, Name

_HOURS = re.compile(
    r"\s*(\d{1,3})(?:(?:[.,](\d{1,2}))|\s*[h:]\s*(\d{1,2})?(?:\s*min)?)?\s*(?:h(?:oras?)?)?\s*"
)


def _hours(value: object) -> object:
    """168, "168h30" ou "168,5" → "168:30". Continua igual se for lido de novo: a API valida duas
    vezes, e minutos soltos virariam horas na segunda."""
    text = str(value).lower() if isinstance(value, int | float | str) else ""
    match = _HOURS.fullmatch(text)
    if isinstance(value, bool) or match is None or int(match[3] or 0) >= 60:
        raise ValueError(f"Horas inválidas: '{value}'. Use algo como 168 ou 168:30.")
    part = round(float(f"0.{match[2]}") * 60) if match[2] else int(match[3] or 0)
    total = int(match[1]) * 60 + part
    if total > 744 * 60:
        raise ValueError("São mais horas do que cabem num mês.")
    return f"{total // 60}:{total % 60:02d}"


Hours = Annotated[str, BeforeValidator(_hours, json_schema_input_type=float | str)]


def minutes_of(hours: str | None) -> int | None:
    if hours is None:
        return None
    whole, part = hours.split(":")
    return int(whole) * 60 + int(part)


class Terms(BaseModel):
    from_month: str
    gross_cents: int
    weekly_hours: int
    taxed: bool
    dependents: int
    pension_rate: int | None  # centésimos de por cento do bruto
    pension_cents: int | None
    other_cents: int
    pays_extra: bool  # False = banco de horas
    extra_rate: int


class LineKind(StrEnum):
    gross = "gross"
    extra = "extra"
    special = "special"
    rest = "rest"
    missing = "missing"
    inss = "inss"
    pension = "pension"
    tax = "tax"
    other = "other"


class Line(BaseModel):
    kind: LineKind
    name: str
    amount_cents: int  # negativo = desconto


class PaidMonth(BaseModel):
    month: str
    net_cents: int  # estimado
    actual_cents: int


class FixedIncome(BaseModel):
    """A receita fixa das Finanças que representa este salário."""

    id: int
    name: str
    amount_cents: int
    category: str
    day: int


class PensionPlan(BaseModel):
    """O aporte automático da previdência nos Investimentos, para bater com o holerite."""

    id: int
    name: str
    own_cents: int  # 0 = sem aporte cadastrado
    company_cents: int
    day: int | None


class Paycheck(BaseModel):
    month: str
    terms: Terms
    hour_cents: int  # o valor de uma hora comum
    expected_minutes: int
    expected_guessed: bool  # contado pelo calendário, e não informado
    worked_minutes: int | None  # None = não informou: vale o esperado
    special_minutes: int
    balance_minutes: int
    lines: list[Line]
    net_cents: int  # ESTIMATIVA
    usual_net_cents: int  # ESTIMATIVA de um mês sem hora extra nem falta
    actual_cents: int | None  # o que caiu na conta de verdade
    table_year: int  # de que ano são as tabelas de INSS e imposto usadas


class Payroll(BaseModel):
    current: Paycheck | None  # None = falta informar o salário bruto
    paid: list[PaidMonth]  # os meses com valor real, do mais novo para o mais antigo
    fixed_income: FixedIncome | None
    pension_plan: PensionPlan | None  # None = nenhuma previdência cadastrada, ou mais de uma


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PayrollArgs(_Args):
    month: Month = None


class TermsArgs(_Args):
    """Só os campos enviados mudam."""

    gross: Annotated[Amount | None, Field(title="Salário bruto por mês")] = None
    weekly_hours: Annotated[
        int | None,
        Field(title="Horas por semana no contrato", description="44, 40, 36...", ge=1, le=44),
    ] = None
    taxed: Annotated[
        bool | None, Field(title="Desconta INSS e imposto de renda", description="CLT = true")
    ] = None
    dependents: Annotated[int | None, Field(title="Dependentes", ge=0, le=20)] = None
    pension_percent: Annotated[
        Percent | None, Field(title="Previdência privada, % do bruto", le=100)
    ] = None
    pension: Annotated[
        MoneyOrZero | None, Field(title="Previdência privada, valor fixo por mês")
    ] = None
    other: Annotated[
        MoneyOrZero | None,
        Field(title="Outros descontos por mês", description="Plano de saúde, empréstimo..."),
    ] = None
    pays_extra: Annotated[
        bool | None,
        Field(title="A empresa paga hora extra", description="false = banco de horas"),
    ] = None
    extra_rate: Annotated[int | None, Field(title="Adicional da hora extra, %", ge=0, le=300)] = (
        None
    )
    from_month: Annotated[Month, Field(title="Vale a partir de")] = None

    @model_validator(mode="after")
    def _one_pension(self) -> Self:
        if self.pension_percent and self.pension:
            raise ValueError("Informe a previdência em % ou em valor fixo, e não os dois.")
        return self


class IncomeArgs(TermsArgs):
    """O salário e a receita fixa dele, de uma vez."""

    day: Day
    name: Name = "Salário"
    category: CategoryOrGuess = None
    bill: Annotated[int | None, Field(title="Receita fixa que já existe", gt=0)] = None


class PayslipArgs(TermsArgs):
    """O que a pessoa conferiu do holerite: o combinado e, se quiser, o que caiu no mês."""

    month: Annotated[Month, Field(title="Mês do holerite")] = None
    actual: Annotated[Amount | None, Field(title="Valor que caiu na conta")] = None


class MonthArgs(_Args):
    """Só os campos enviados mudam; null volta ao cálculo automático."""

    month: Month = None
    worked: Annotated[Hours | None, Field(title="Horas feitas no mês")] = None
    expected: Annotated[Hours | None, Field(title="Horas esperadas no mês")] = None
    special: Annotated[Hours | None, Field(title="Das horas feitas, as de domingo ou feriado")] = (
        None
    )
    actual: Annotated[
        MoneyOrZero | None, Field(title="Valor real que caiu na conta", description="Líquido")
    ] = None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if not self.model_fields_set - {"month"}:
            raise ValueError("Diga as horas do mês ou o valor que caiu na conta.")
        return self
