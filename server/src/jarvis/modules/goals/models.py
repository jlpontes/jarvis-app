"""Formas de dados das metas."""

from datetime import date as Date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from jarvis.modules.finance.models import DayOrToday
from jarvis.modules.finance.money import parse_amount
from jarvis.modules.routine.models import Unit as HabitUnit
from jarvis.modules.tasks.models import DueDate, Title


class Measure(StrEnum):
    steps = "steps"  # os passos, que são tarefas
    money = "money"
    habit = "habit"  # o que a pessoa registra num hábito
    number = "number"  # um número que ela atualiza: peso, livros, nota


class Follows(StrEnum):
    """De onde sai o valor de uma meta de dinheiro."""

    noted = "noted"  # a pessoa diz quanto guardou
    reserve = "reserve"
    invested = "invested"


class GoalStep(BaseModel):
    task_id: int
    title: str
    due_date: Date | None
    done: bool


class GoalEntry(BaseModel):
    """O que a pessoa anotou num dia: o total, ou quanto somou."""

    id: int
    date: Date
    text: str
    added: bool


class Goal(BaseModel):
    id: int
    title: str
    why: str
    measure: Measure
    unit: str | None
    follows: Follows
    investment_id: int | None
    habit: str | None
    habit_unit: HabitUnit | None
    source: str  # de onde sai o progresso, em palavras
    due: Date | None
    started: Date
    done_on: Date | None
    # Os números crus servem para a barra e para editar; os textos já vêm com a unidade certa.
    current: int | None  # None = ainda não há o que medir
    target: int | None
    percent: int | None  # de 0 a 100, sempre para baixo: 99,9% não é 100%
    reached: bool
    estimated: bool  # parte do valor é estimativa (rendimento desde o último saldo)
    current_text: str | None
    target_text: str | None
    left_text: str | None
    needed_text: str | None  # quanto por mês para chegar no prazo
    pace_days: int | None  # os dias que entraram na previsão
    forecast: Date | None  # PROJEÇÃO: quando chega, no ritmo desses dias
    steps: list[GoalStep]
    entries: list[GoalEntry]  # as últimas, da mais nova para a mais antiga


class Noted(BaseModel):
    goal: Goal
    entry_id: int


class StepAdded(BaseModel):
    goal: Goal
    task_id: int


# --- Argumentos ---

BARE = "bare"  # marca um número sem moeda, para o cartão não escrever "R$ 78,00" num peso


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _blank(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


Value = Annotated[Decimal, BeforeValidator(parse_amount), BARE]
Unit = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None,
    BeforeValidator(_blank),
    Field(title="Unidade", description="Só com measure=number. Ex.: kg, livros"),
]
Why = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=300),
    Field(title="Motivo", description="Só se a pessoa disse"),
]
GoalRef = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=160),
    Field(title="Meta", description="O nome da meta"),
]
GoalTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    Field(title="Nome", description="Curto, ex.: Viagem para o Chile"),
]
GoalId = Annotated[int, Field(title="Id", gt=0)]


class NoArgs(_Args):
    pass


class NewGoalArgs(_Args):
    title: GoalTitle
    measure: Annotated[
        Measure,
        Field(
            title="Como medir",
            description="money=juntar dinheiro; number=um número que ela acompanha (peso, livros);"
            " habit=somar um hábito da rotina; steps=um projeto, feito de tarefas",
        ),
    ]
    target: Annotated[
        Value | None,
        Field(
            title="Alvo",
            description="Aonde quer chegar: reais, o número, ou as horas/páginas/vezes do hábito",
        ),
    ] = None
    unit: Unit = None
    current: Annotated[
        Value | None, Field(title="Quanto já tem", description="Só se a pessoa disse")
    ] = None
    habit: Annotated[
        str | None,
        BeforeValidator(_blank),
        Field(title="Hábito", description="Só com measure=habit"),
    ] = None
    follows: Annotated[
        Follows,
        Field(
            title="Acompanha",
            description="Só com money: reserve=a reserva; invested=os investimentos;"
            " noted=ela diz quanto guardou",
        ),
    ] = Follows.noted
    due: DueDate = None
    why: Why = ""


class SaveGoalArgs(NewGoalArgs):
    id: Annotated[int | None, Field(title="Id", gt=0)] = None
    investment_id: Annotated[
        int | None, Field(title="Investimento", description="Vazio = o total", gt=0)
    ] = None


class NoteGoalArgs(_Args):
    goal: GoalRef
    added: Annotated[
        Value | None,
        Field(
            title="Somou",
            description="O que entrou agora: “guardei 300” → 300; “terminei um livro” → 1",
        ),
    ] = None
    total: Annotated[
        Value | None,
        Field(
            title="Total", description="Só quando ela diz como está ao todo: “estou com 78 kg” → 78"
        ),
    ] = None
    date: DayOrToday = None


class StepArgs(_Args):
    goal: GoalRef
    title: Title
    due_date: DueDate = None


class ChangeGoalArgs(_Args):
    """Só os campos enviados mudam."""

    goal: GoalRef
    title: Annotated[GoalTitle | None, Field(title="Nome")] = None
    target: Annotated[Value | None, Field(title="Alvo")] = None
    due: DueDate = None
    done: Annotated[bool | None, Field(title="Concluída")] = None


class GoalRefArgs(_Args):
    goal: GoalRef


class EntryArgs(_Args):
    id: GoalId
