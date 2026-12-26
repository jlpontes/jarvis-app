"""Formas de dados do módulo de avisos."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from jarvis.modules.tasks.models import Task, parse_time


class Notice(BaseModel):
    id: int
    title: str
    text: str
    created_at: datetime  # UTC
    sent_at: datetime | None  # None = não apareceu na tela do Mac


class NoticeSettings(BaseModel):
    summary_time: str | None  # "HH:MM"; None = sem resumo diário


class DaySummary(BaseModel):
    date: date
    overdue: list[Task]
    today: list[Task]
    mode: str | None  # o modo do dia; None = rotina ainda vazia
    habits: list[str]  # hábitos em aberto
    spent_yesterday_cents: int
    month_expense_cents: int
    month_balance_cents: int


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class SettingsArgs(_Args):
    summary_time: Annotated[str, BeforeValidator(parse_time), Field(title="Hora do resumo")]
