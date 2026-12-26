"""Formas de dados do módulo de treino, e só a parte do backup do GymApp que interessa aqui."""

from datetime import date as Date
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

# --- O backup do GymApp (docs/DADOS.md de lá). Horas em milissegundos. ---

NEWEST_FORMAT = 3
type Millis = Annotated[float, Field(gt=0, lt=4e12)]


class _FromGym(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class GymSet(_FromGym):
    done: bool = False


class GymExercise(_FromGym):
    sets: list[GymSet] = Field(default_factory=list[GymSet])


class GymBlock(_FromGym):
    warmup: bool = False
    exercises: list[GymExercise] = Field(default_factory=list[GymExercise])


class GymSession(_FromGym):
    id: Annotated[str, Field(min_length=1, max_length=100)]
    name: Annotated[str, Field(alias="workoutName", max_length=200)]
    started: Annotated[Millis, Field(alias="startedAt")]
    finished: Annotated[Millis | None, Field(alias="finishedAt")] = None
    blocks: list[GymBlock] = Field(default_factory=list[GymBlock])


class GymBody(_FromGym):
    id: Annotated[str, Field(min_length=1, max_length=100)]
    date: Millis
    weight: Annotated[float | None, Field(gt=0, lt=500)] = None


class GymBackup(_FromGym):
    version: int = 1
    exported: Annotated[datetime | None, Field(alias="exportedAt")] = None
    sessions: list[GymSession]
    body: list[GymBody] = Field(default_factory=list[GymBody])


# --- O que o Jarvis guarda e mostra ---


class TrainingSession(BaseModel):
    id: str
    name: str
    date: Date
    minutes: int
    sets: int


class TrainingWeek(BaseModel):
    start: Date
    sessions: int
    minutes: int


class Training(BaseModel):
    habit_id: int | None  # o hábito que os treinos registram sozinhos
    imported_at: datetime | None
    exported_at: datetime | None  # quando o GymApp gerou o arquivo
    total: int
    recent: list[TrainingSession]
    next_name: str | None  # a próxima ficha, se os treinos seguem um ciclo claro
    weeks: list[TrainingWeek]  # as 8 últimas, da mais antiga para a atual
    weight_g: int | None
    weight_date: Date | None
    weight_change_g: int | None  # contra o peso de cerca de 4 semanas antes


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class ImportArgs(_Args):
    backup: Annotated[dict[str, Any], Field(title="Backup do GymApp")]


class LinkArgs(_Args):
    habit_id: Annotated[int | None, Field(title="Hábito", gt=0)]
