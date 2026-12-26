"""Formas de dados do módulo de rotina."""

from datetime import date as Date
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

from jarvis.modules.tasks.models import parse_time

MAX_AMOUNT = 1440  # minutos num dia; sobra para páginas


class Unit(StrEnum):
    check = "check"  # fez ou não fez
    minutes = "minutes"
    pages = "pages"


class Level(StrEnum):
    """Nunca existe "falhou": o dia sem registro é só um dia sem registro."""

    none = "none"
    started = "started"  # começou, ainda abaixo do mínimo
    kept = "kept"  # fez o mínimo do modo: hábito mantido
    full = "full"  # fez a meta cheia


class ModeSource(StrEnum):
    chosen = "chosen"  # a pessoa escolheu para este dia
    agenda = "agenda"  # um compromisso ou feriado do dia pede este modo
    rule = "rule"  # veio da semana ou do semestre
    default = "default"


class Habit(BaseModel):
    id: int
    name: str
    unit: Unit
    note: str | None
    weekly_target: int | None  # None = todo dia em que o modo pede
    north: bool  # os minutos somam no Norte
    remind_at: str | None  # "HH:MM": avisa a essa hora, se ainda não estiver feito


class ModeItem(BaseModel):
    habit_id: int | None  # None = compromisso, só com título
    title: str
    note: str | None
    start_time: str | None  # "HH:MM"
    end_time: str | None
    target: int | None
    min_target: int | None


class Mode(BaseModel):
    id: int
    name: str
    is_default: bool
    items: list[ModeItem]


class Rule(BaseModel):
    id: int
    mode_id: int
    label: str | None
    weekdays: list[int]  # 0 = segunda
    start_date: Date | None  # None = vale sempre
    end_date: Date | None


class ModeLink(BaseModel):
    """Com este compromisso na agenda, o dia fica neste modo."""

    name: str
    mode_id: int


class RoutineConfig(BaseModel):
    north: str | None
    modes: list[Mode]
    habits: list[Habit]
    rules: list[Rule]
    links: list[ModeLink]
    holiday_mode_id: int | None  # o modo dos feriados; None = feriado não muda nada


class DayItem(ModeItem):
    unit: Unit | None  # None = compromisso
    north: bool
    amount: int
    level: Level
    weekly_target: int | None
    week_count: int  # dias mantidos nesta semana, até o fim deste dia
    optional: bool  # a meta da semana já foi cumprida: hoje é bônus


class DayPlan(BaseModel):
    date: Date
    mode_id: int
    mode_name: str
    mode_source: ModeSource
    mode_label: str | None  # o nome da regra, ex.: "Semestre 2027.1"
    items: list[DayItem]
    kept: int
    expected: int


class DayDot(BaseModel):
    date: Date
    mode_id: int
    mode_name: str
    kept: int
    expected: int


class HabitWeek(BaseModel):
    habit_id: int
    name: str
    weekly_target: int | None
    count: int
    levels: list[Level]  # de segunda a domingo


class North(BaseModel):
    text: str | None
    week_minutes: int
    month_minutes: int
    total_minutes: int


class Week(BaseModel):
    start: Date  # segunda-feira
    days: list[DayDot]
    habits: list[HabitWeek]
    north: North


# --- Argumentos ---

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    Field(title="Nome"),
]


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


Note = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None,
    BeforeValidator(_blank_to_none),
    Field(title="Observação"),
]
Clock = Annotated[str | None, BeforeValidator(parse_time), Field(title="Hora")]
RowId = Annotated[int, Field(title="Id", gt=0)]
Amount = Annotated[int, Field(title="Quantidade", ge=1, le=MAX_AMOUNT)]
HabitRef = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    Field(title="Hábito", description="O nome do hábito"),
]
Day = Annotated[Date | None, Field(title="Dia", description="Vazio = hoje")]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class DayArgs(_Args):
    date: Day = None


class CheckinArgs(_Args):
    habit: HabitRef
    amount: Annotated[
        Amount | None,
        Field(
            title="Quantidade",
            description="Minutos ou páginas, só se a pessoa disse quanto. Vazio = a meta do dia",
        ),
    ] = None
    minimum: Annotated[
        bool, Field(title="Só o mínimo", description="true se a pessoa disse que fez só o mínimo")
    ] = False
    date: Day = None


class CorrectArgs(_Args):
    habit: HabitRef
    amount: Annotated[
        int,
        Field(
            title="Total do dia",
            description="Minutos ou páginas do dia inteiro (feito/não feito: 1 ou 0). 0 apaga",
            ge=0,
            le=MAX_AMOUNT,
        ),
    ]
    date: Day = None


class TakeBackArgs(_Args):
    habit_id: Annotated[int, Field(title="Hábito", gt=0)]
    date: Annotated[Date, Field(title="Dia")]
    before: Annotated[int, Field(title="Quanto havia antes", ge=0, le=MAX_AMOUNT)]
    after: Annotated[int, Field(title="Quanto ficou depois", ge=0, le=MAX_AMOUNT)]


class DayRangeArgs(_Args):
    date: Day = None
    until: Annotated[
        Date | None, Field(title="Até", description="Último dia, para vários dias seguidos")
    ] = None


class ChooseModeArgs(DayRangeArgs):
    mode: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
        Field(title="Modo", description="O nome do modo do dia"),
    ]


class NorthArgs(_Args):
    text: Note


class SaveHabitArgs(_Args):
    """Sem `id`, cria. Com `id`, troca todos os campos."""

    id: RowId | None = None
    name: Name
    unit: Annotated[Unit, Field(title="Medida")] = Unit.check
    note: Note = None
    weekly_target: Annotated[int | None, Field(title="Vezes por semana", ge=1, le=7)] = None
    north: bool = False
    remind_at: Annotated[Clock, Field(title="Lembrar às", description="HH:MM")] = None


class RemindArgs(_Args):
    habit: HabitRef
    time: Annotated[Clock, Field(title="Hora", description="HH:MM. Vazio = parar")] = None


class GoalArgs(_Args):
    """Só os campos enviados mudam."""

    habit: HabitRef
    amount: Annotated[
        Amount | None, Field(title="Meta por dia", description="Em minutos ou páginas")
    ] = None
    per_week: Annotated[int | None, Field(title="Vezes por semana", ge=1, le=7)] = None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if self.amount is None and self.per_week is None:
            raise ValueError("Diga a meta por dia ou quantas vezes por semana.")
        return self


class NewHabitArgs(_Args):
    name: Name
    amount: Annotated[
        Amount | None, Field(title="Meta por dia", description="Em minutos ou páginas, se disser")
    ] = None
    unit: Annotated[
        Unit | None,
        Field(title="Medida", description="minutes=minutos, pages=páginas, check=só fez ou não"),
    ] = None
    per_week: Annotated[int | None, Field(title="Vezes por semana", ge=1, le=7)] = None

    @model_validator(mode="after")
    def _measured(self) -> Self:
        if self.amount and self.unit in (None, Unit.check):
            self.unit = Unit.minutes
        return self


class HabitIdArgs(_Args):
    id: RowId


class ItemIn(_Args):
    habit_id: RowId | None = None
    title: Annotated[Name | None, BeforeValidator(_blank_to_none)] = None
    note: Note = None
    start_time: Clock = None
    end_time: Clock = None
    target: Amount | None = None
    min_target: Amount | None = None

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if (self.habit_id is None) == (self.title is None):
            raise ValueError("Cada linha do modo é um hábito ou um compromisso com título.")
        if self.end_time and (not self.start_time or self.end_time <= self.start_time):
            raise ValueError("A hora do fim precisa ser depois do começo.")
        if self.target and self.min_target and self.min_target > self.target:
            raise ValueError("O mínimo não pode ser maior que a meta.")
        return self


class SaveModeArgs(_Args):
    """Sem `id`, cria. Com `id`, troca o nome e todas as linhas."""

    id: RowId | None = None
    name: Name
    items: Annotated[list[ItemIn], Field(title="Linhas", max_length=40)] = Field(
        default_factory=list[ItemIn]
    )


class ModeIdArgs(_Args):
    id: RowId


class SaveRuleArgs(_Args):
    """Sem `id`, cria. Com `id`, troca todos os campos."""

    id: RowId | None = None
    mode_id: RowId
    label: Note = None
    weekdays: Annotated[
        list[Annotated[int, Field(ge=0, le=6)]], Field(title="Dias da semana", max_length=7)
    ]
    start_date: Annotated[Date | None, Field(title="Começo")] = None
    end_date: Annotated[Date | None, Field(title="Fim")] = None

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if not self.weekdays:
            raise ValueError("Escolha pelo menos um dia da semana.")
        if (self.start_date is None) != (self.end_date is None):
            raise ValueError("Preencha o começo e o fim, ou deixe os dois vazios.")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("O fim precisa ser depois do começo.")
        self.weekdays = sorted(set(self.weekdays))
        return self


class LinkAgendaArgs(_Args):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    mode_id: Annotated[RowId | None, Field(title="Modo", description="null = desligar")]


class HolidayModeArgs(_Args):
    mode_id: Annotated[RowId | None, Field(title="Modo", description="null = nenhum")]


class RuleIdArgs(_Args):
    id: RowId
