"""Formas de dados dos gráficos no tempo."""

from datetime import date as Date
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Period(StrEnum):
    quarter = "quarter"  # 13 semanas
    half = "half"  # 26 semanas
    year = "year"  # 12 meses


class ChartForm(StrEnum):
    line = "line"  # quanto havia em cada momento
    bars = "bars"  # quanto foi feito em cada intervalo


class ChartUnit(StrEnum):
    """Só para as marcas do eixo: os valores já vêm escritos."""

    money = "money"  # centavos
    minutes = "minutes"
    amount = "amount"  # dias, páginas, tarefas
    hundredths = "hundredths"  # um número da pessoa, com duas casas


class ChartPoint(BaseModel):
    start: Date
    end: Date  # numa linha, o dia do valor
    value: int | None  # None = antes de haver registro, e não zero
    text: str
    estimated: bool  # parte do valor é rendimento estimado
    open: bool  # o intervalo ainda não acabou


class ChartTarget(BaseModel):
    value: int
    text: str


class Series(BaseModel):
    key: str
    title: str
    form: ChartForm
    unit: ChartUnit
    points: list[ChartPoint]
    notes: list[str]  # o que os números dizem, já calculado
    target: ChartTarget | None = None


class Evolution(BaseModel):
    period: Period
    start: Date
    end: Date
    series: list[Series]


class PeriodArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: Annotated[
        Period,
        Field(title="Período", description="quarter=3 meses, half=6 meses, year=12 meses"),
    ] = Period.quarter
