"""Formas de dados do planejamento: orçamentos, contas fixas e a meta de liberdade."""

from datetime import date as Date
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from jarvis.modules.finance.models import (
    Amount,
    Category,
    CategoryOrGuess,
    DayOrToday,
    Kind,
    KindIn,
    Month,
)
from jarvis.modules.finance.money import parse_amount


class Budget(BaseModel):
    category: str
    limit_cents: int
    spent_cents: int  # no mês da consulta


class Lookalike(BaseModel):
    """Um lançamento com o valor exato da conta, mas com outro nome."""

    id: int
    description: str
    amount_cents: int


class Bill(BaseModel):
    """Uma conta fixa num mês."""

    id: int
    name: str
    kind: Kind
    amount_cents: int  # o valor esperado
    category: str
    day: int
    month: str
    due_date: Date
    paid_cents: int | None  # None = em aberto
    on_card: bool  # cobrada sozinha no cartão
    transaction_id: int | None  # o lançamento que paga esta conta
    lookalike: Lookalike | None  # em aberto, mas talvez já lançada: vale perguntar


class MonthFlow(BaseModel):
    month: str
    income_cents: int
    expense_cents: int
    saved_percent: int | None  # None = mês sem receita


class Freedom(BaseModel):
    """Quanto tempo a pessoa vive com o que guardou, sem salário."""

    reserve_cents: int | None
    reserve_date: Date | None
    goal_months: int | None
    cost_cents: int | None  # custo de um mês
    cost_informed: bool  # a pessoa informou o custo, em vez de vir da média
    cost_months: int  # quantos meses completos entraram na média
    months: float | None  # reserva ÷ custo
    monthly_saving_cents: int | None  # média guardada nos meses completos
    months_to_goal: int | None  # PROJEÇÃO, no ritmo dessa média


class Overview(BaseModel):
    month: str
    expense_cents: int
    before_cents: int  # gastos do mês anterior até o mesmo dia
    open_expense_cents: int  # PREVISTO: contas em aberto neste mês
    open_income_cents: int  # PREVISTO: receitas fixas que ainda não entraram
    budgets: list[Budget]
    bills: list[Bill]
    months: list[MonthFlow]  # os 6 últimos, do mais antigo para o mês da consulta
    freedom: Freedom


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _amount_or_zero(value: object) -> object:
    is_zero = str(value).strip() in {"0", "0.0", "0,00", "0.00"}
    return Decimal(0) if is_zero else parse_amount(value)


Day = Annotated[int, Field(title="Dia do vencimento", ge=1, le=31)]
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
    Field(title="Nome da conta"),
]


class NoArgs(_Args):
    pass


class OverviewArgs(_Args):
    month: Month = None


class BudgetArgs(_Args):
    category: Category
    limit: Annotated[Amount | None, Field(title="Limite por mês", description="null = sem limite")]


class NewBillArgs(_Args):
    name: Name
    amount: Amount
    day: Day
    kind: KindIn = Kind.expense
    category: CategoryOrGuess = None
    on_card: Annotated[
        bool, Field(title="No cartão", description="true só se é cobrada sozinha no cartão")
    ] = False


class EditBillArgs(NewBillArgs):
    id: Annotated[int, Field(title="Id", gt=0)]


class ChangeBillArgs(_Args):
    """Só os campos enviados mudam."""

    bill: Annotated[str, Field(title="Conta", description="Nome ou número", min_length=1)]
    amount: Annotated[Amount | None, Field(title="Valor novo")] = None
    day: Annotated[Day | None, Field(title="Dia novo")] = None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if self.amount is None and self.day is None:
            raise ValueError("Diga o valor novo ou o dia novo.")
        return self


class BillArgs(_Args):
    bill: Annotated[str, Field(title="Conta", description="Nome ou número", min_length=1)]


class PayBillArgs(BillArgs):
    amount: Annotated[Amount | None, Field(title="Valor pago", description="Só se mudou")] = None
    date: DayOrToday = None
    month: Annotated[Month, Field(title="Mês da conta", description="Só se a pessoa disser")] = None


class BillMonthArgs(BillArgs):
    month: Annotated[Month, Field(title="Mês da conta")] = None


class LinkBillArgs(BillArgs):
    transaction_id: Annotated[int, Field(title="Lançamento", gt=0)]


class ReserveDayArgs(_Args):
    date: Annotated[Date, Field(title="Dia em que o valor foi anotado")]


class FreedomArgs(_Args):
    """Só os campos enviados mudam."""

    reserve: Annotated[
        Annotated[Decimal, BeforeValidator(_amount_or_zero)] | None,
        Field(title="Total guardado", description="Quanto a pessoa tem guardado hoje, em reais"),
    ] = None
    goal_months: Annotated[
        int | None, Field(title="Meta", description="Meses de vida guardados", gt=0, le=600)
    ] = None
    monthly_cost: Annotated[
        Amount | None, Field(title="Custo de um mês", description="null = usar a média real")
    ] = None
