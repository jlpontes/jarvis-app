"""Formas de dados dos primeiros passos."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from jarvis.modules.routine.models import Amount, Name, Unit
from jarvis.modules.tasks.models import parse_time


class StepKey(StrEnum):
    routine = "routine"
    income = "income"
    bills = "bills"
    classes = "classes"
    reserve = "reserve"
    statement = "statement"
    investments = "investments"


class StepState(StrEnum):
    todo = "todo"
    done = "done"
    skipped = "skipped"  # a pessoa disse que não usa; pode voltar atrás


class Step(BaseModel):
    key: StepKey
    title: str
    detail: str  # o que passa a funcionar com isso
    state: StepState


class Setup(BaseModel):
    steps: list[Step]
    left: int
    hidden: bool  # a pessoa tirou o cartão de Hoje; a tela continua disponível


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class SkipStepArgs(_Args):
    key: StepKey
    skip: bool = True


class HideArgs(_Args):
    hide: bool = True


class Where(StrEnum):
    all = "all"
    weekdays = "weekdays"
    weekend = "weekend"


class HabitIn(_Args):
    name: Name
    unit: Unit = Unit.check
    target: Annotated[Amount | None, Field(title="Meta do dia")] = None
    min_target: Annotated[Amount | None, Field(title="Mínimo")] = None
    weekly_target: Annotated[int | None, Field(title="Vezes por semana", ge=1, le=7)] = None
    north: bool = False
    where: Where = Where.all

    @model_validator(mode="after")
    def _measured(self) -> Self:
        if self.unit is not Unit.check and self.target is None:
            raise ValueError(f"Falta a meta de {self.name}.")
        return self


Clock = Annotated[str | None, BeforeValidator(parse_time)]


class BuildRoutineArgs(_Args):
    wake: Annotated[Clock, Field(title="Acorda", description="HH:MM")] = None
    sleep: Annotated[Clock, Field(title="Dorme", description="HH:MM")] = None
    work_start: Annotated[Clock, Field(title="Trabalho começa")] = None
    work_end: Annotated[Clock, Field(title="Trabalho termina")] = None
    habits: Annotated[list[HabitIn], Field(title="Hábitos", max_length=20)]
