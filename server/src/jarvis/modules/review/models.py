"""Formas de dados do módulo de revisão."""

from datetime import date as Date
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from jarvis.modules.agenda.models import Event
from jarvis.modules.finance.models import CategoryTotal
from jarvis.modules.learning.models import Note
from jarvis.modules.routine.models import DayDot, Week


class DayNote(BaseModel):
    date: Date
    text: str


class PastReview(BaseModel):
    week: Date  # a segunda-feira
    learned: str | None
    focus: str | None
    done_at: datetime


class Rituals(BaseModel):
    """O que a tela Meu dia precisa saber."""

    note: str | None  # a nota de hoje
    focus: str | None  # o tema desta semana, escolhido na revisão passada
    review_week: Date | None  # a semana que espera revisão, se houver
    usual: list[int]  # hábitos que quase sempre são feitos: já vêm marcados ao fechar o dia


class WeekFacts(BaseModel):
    """O que ficou registrado numa semana, fora a rotina."""

    spent_cents: int
    categories: list[CategoryTotal]  # as maiores primeiro
    tasks_done: int
    workouts: int


class WeekReview(BaseModel):
    week: Week
    kept: int  # hábitos mantidos na semana, somando os dias
    kept_before: int  # na semana anterior
    north_before: int  # minutos do Norte na semana anterior
    ongoing: bool  # a semana ainda não acabou: comparar com a anterior seria injusto
    facts: WeekFacts
    facts_before: WeekFacts
    notes: list[DayNote]
    learnings: list[Note]  # o que entrou no diário de aprendizado na semana
    next_days: list[DayDot]
    next_events: list[Event]
    current_focus: str | None  # o tema desta semana, escolhido na revisão anterior
    learned: str | None
    focus: str | None  # o tema da semana seguinte
    done_at: datetime | None


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
OptionalText = Annotated[LongText | None, BeforeValidator(_blank_to_none)]
Day = Annotated[Date | None, Field(title="Dia", description="Vazio = hoje")]


class NoArgs(_Args):
    pass


class WriteArgs(_Args):
    text: Annotated[LongText, Field(title="Texto", min_length=1)]
    date: Day = None


class SaveDayArgs(_Args):
    text: Annotated[OptionalText, Field(title="Texto")]
    date: Day = None


class WeekArgs(_Args):
    date: Annotated[Date | None, Field(title="Dia", description="Qualquer dia da semana")] = None


class CloseDayArgs(_Args):
    """`text` ausente não mexe na nota do dia. `date`: a tela pode ter virado a meia-noite."""

    date: Day = None
    text: Annotated[OptionalText, Field(title="Como foi o dia")] = None
    habits: Annotated[list[int], Field(title="Hábitos feitos", max_length=40)] = Field(
        default_factory=list[int]
    )


class SaveWeekArgs(WeekArgs):
    learned: Annotated[OptionalText, Field(title="O que aprendi")] = None
    focus: Annotated[OptionalText, Field(title="Tema da próxima semana")] = None
