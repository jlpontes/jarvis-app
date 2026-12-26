"""Formas de dados do fechamento do mês. Tudo aqui já aconteceu: nada é previsto."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from jarvis.modules.finance.models import Month


class CategoryChange(BaseModel):
    category: str
    total_cents: int
    usual_cents: int | None  # a média dos meses anteriores; None = ainda não dá para dizer


class PlaceTotal(BaseModel):
    name: str
    total_cents: int
    count: int


class HabitMonth(BaseModel):
    name: str
    days: int
    before: int | None  # no mês anterior; None = a rotina ainda não existia


class LimitIdea(BaseModel):
    """Um limite que a pessoa pode aceitar para o mês seguinte."""

    category: str
    total_cents: int
    usual_cents: int
    limit_cents: int


class MonthReport(BaseModel):
    month: str
    partial: bool  # o mês ainda não acabou: sem comparações, que seriam injustas
    income_cents: int
    expense_cents: int
    saved_percent: int | None
    usual_expense_cents: int | None
    usual_months: int  # quantos meses entraram na média
    categories: list[CategoryChange]  # as maiores primeiro
    places: list[PlaceTotal]  # fora as contas fixas
    fees_cents: int  # juros e multas
    kept_limits: int  # limites respeitados
    limits: int  # limites que existem
    invested_cents: int  # do próprio bolso
    company_cents: int  # o que a empresa pôs na previdência
    earned_cents: int  # quanto os investimentos renderam, pela estimativa
    habits: list[HabitMonth]
    north_minutes: int
    north_before: int
    workouts: int
    tasks_done: int
    learnings: int
    diary_days: int
    ideas: list[LimitIdea]
    empty: bool


class ReportArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month: Annotated[
        Month,
        Field(description="AAAA-MM. Vazio = o atual, ou o que acabou de fechar nos primeiros dias"),
    ] = None
