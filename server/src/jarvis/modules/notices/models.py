"""Formas de dados do módulo de avisos."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from jarvis.modules.agenda.models import Event
from jarvis.modules.planning.models import Bill
from jarvis.modules.tasks.models import Task, parse_time


class Notice(BaseModel):
    id: int
    title: str
    text: str
    created_at: datetime  # UTC
    sent_at: datetime | None  # None = não apareceu na tela do Mac


class NoticeSettings(BaseModel):
    summary_time: str | None  # "HH:MM"; None = sem resumo diário
    evening_time: str | None  # convite para fechar o dia
    review_time: str | None  # aos domingos: convite para a revisão da semana


class Coming(BaseModel):
    title: str
    date: date


class DaySummary(BaseModel):
    date: date
    events: list[Event]  # a agenda do dia
    overdue: list[Task]
    today: list[Task]
    mode: str | None  # o modo do dia; None = rotina ainda vazia
    habits: list[str]  # hábitos em aberto
    bills: list[Bill]  # contas fixas que vencem em breve ou seguem em aberto
    coming: list[Coming]  # provas e entregas dos próximos dias
    daily_cents: int | None  # PREVISTO: quanto dá para gastar por dia; None = sem renda fixa
    spent_yesterday_cents: int
    month_expense_cents: int
    month_balance_cents: int


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


type _Clock = Annotated[str | None, BeforeValidator(parse_time)]


class SettingsArgs(_Args):
    """Só os campos enviados mudam. `null` desliga."""

    summary_time: Annotated[_Clock, Field(title="Hora do resumo da manhã")] = None
    evening_time: Annotated[_Clock, Field(title="Hora do aviso para fechar o dia")] = None
    review_time: Annotated[_Clock, Field(title="Hora do aviso da revisão de domingo")] = None
