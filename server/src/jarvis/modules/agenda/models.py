"""Formas de dados da agenda."""

from datetime import date as Date
from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from jarvis.modules.tasks.models import parse_time


class Event(BaseModel):
    """Um compromisso num dia."""

    key: str  # único por dia
    id: int | None  # None = veio de um calendário assinado, só leitura
    title: str
    date: Date
    start_time: str | None  # "HH:MM"; None = o dia todo
    end_time: str | None
    place: str | None
    weekly: bool
    until: Date | None
    source: str | None  # o nome do calendário assinado
    skipped: bool = False  # é semanal e a pessoa disse que neste dia não tem
    missed: bool = False  # teve, e a pessoa faltou
    yearly: bool = False


class Attendance(BaseModel):
    """As faltas numa aula, em dias. Terça e quinta com o mesmo nome contam juntas."""

    title: str
    missed: list[Date]
    classes: int | None  # dias de aula até o fim do semestre; None = a aula não tem fim marcado
    limit: int | None  # quantos dias dá para faltar com 75% de presença
    left: int | None


class Holiday(BaseModel):
    date: Date
    name: str


class Feed(BaseModel):
    name: str
    fetched_at: datetime | None
    error: str | None


class Agenda(BaseModel):
    start: Date
    end: Date
    events: list[Event]
    holidays: list[Holiday]
    feeds: list[Feed]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


Clock = Annotated[str | None, BeforeValidator(parse_time)]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(title="Compromisso"),
]
Place = Annotated[
    str | None, StringConstraints(strip_whitespace=True, max_length=200), Field(title="Lugar")
]


class ViewArgs(_Args):
    start: Annotated[Date | None, Field(title="Primeiro dia", description="Vazio = hoje")] = None
    days: Annotated[int, Field(title="Quantos dias", ge=1, le=62)] = 7
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=200),
        Field(title="Procurar", description="Um nome, para achar o dia dele em qualquer data"),
    ] = ""


class CreateArgs(_Args):
    title: Title
    date: Annotated[Date, Field(title="Dia")]
    start_time: Annotated[Clock, Field(title="Começa", description="HH:MM")] = None
    end_time: Annotated[Clock, Field(title="Termina", description="HH:MM, só se disser")] = None
    place: Place = None
    weekly: Annotated[bool, Field(title="Toda semana")] = False
    yearly: Annotated[bool, Field(title="Todo ano", description="Aniversário, por exemplo")] = False
    until: Annotated[Date | None, Field(title="Repete até")] = None

    @model_validator(mode="after")
    def _makes_sense(self) -> CreateArgs:
        if self.end_time and not (self.start_time and self.end_time > self.start_time):
            raise ValueError("A hora do fim precisa ser depois da hora do começo.")
        if self.weekly and self.yearly:
            raise ValueError("Escolha: toda semana ou todo ano.")
        if self.until and (not self.weekly or self.until < self.date):
            raise ValueError("O fim da repetição precisa vir depois do primeiro dia.")
        return self


class EditArgs(_Args):
    """Só os campos enviados mudam. Um que se repete muda em todas as semanas."""

    id: Annotated[int, Field(title="Id", gt=0)]
    title: Annotated[Title | None, Field(title="Compromisso")] = None
    date: Annotated[Date | None, Field(title="Dia")] = None
    start_time: Annotated[Clock, Field(title="Começa", description="HH:MM")] = None
    end_time: Annotated[Clock, Field(title="Termina", description="HH:MM")] = None
    place: Place = None
    weekly: Annotated[bool | None, Field(title="Toda semana")] = None
    yearly: Annotated[bool | None, Field(title="Todo ano")] = None
    until: Annotated[Date | None, Field(title="Repete até")] = None


class IdArgs(_Args):
    id: Annotated[int, Field(title="Id", gt=0)]


class AbsenceArgs(_Args):
    title: Annotated[str, Field(title="Aula", description="Nome ou número na agenda", min_length=1)]
    date: Annotated[Date | None, Field(title="Dia", description="Vazio = a última aula")] = None
    missed: Annotated[bool, Field(title="Faltou", description="false desfaz a falta")] = True


class SkipArgs(IdArgs):
    date: Annotated[Date, Field(title="Dia")]
