"""O que o assistente devolve para a tela."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class ProposalStatus(StrEnum):
    pending = "pending"  # esperando a pessoa
    done = "done"  # aprovada e executada
    rejected = "rejected"
    failed = "failed"  # aprovada, mas a ação deu erro
    expired = "expired"
    replaced = "replaced"  # a pessoa pediu o mesmo de novo: vale o cartão mais novo


class UndoState(StrEnum):
    ready = "ready"  # dá para desfazer com um toque
    done = "done"  # a pessoa desfez


class ActionDone(BaseModel):
    """Algo que o Jarvis executou de verdade nesta resposta (não o que a IA diz ter feito)."""

    module: str
    action: str
    ok: bool
    message: str
    reads: bool = False  # só consultou
    source: str = ""  # o que ele olhou para responder: "a agenda". Vazio nas conversas antigas.
    undo: UndoState | None = None


class Proposal(BaseModel):
    id: int
    module: str
    action: str
    title: str  # "Apaga uma tarefa"
    target: str | None  # "#3 [ ] Comprar pão"
    changes: list[str]  # ["Prazo: 20/11/2026"]
    status: ProposalStatus
    result: str | None
    position: int | None  # onde está em `actions`, se o que foi aprovado se desfaz


class Turn(BaseModel):
    """Uma pergunta e a resposta."""

    id: int
    user_text: str
    reply: str
    actions: list[ActionDone]
    proposals: list[Proposal]
    created_at: datetime


class WorkStep(BaseModel):
    """Algo que o Jarvis já fez numa resposta que ainda não terminou."""

    text: str
    ok: bool
    waiting: bool  # virou um cartão, que espera o ok da pessoa


class Working(BaseModel):
    """Uma pergunta que ainda está sendo respondida."""

    turn_id: int  # o mesmo `id` do Turn, quando ele ficar pronto
    text: str
    steps: list[WorkStep]
    stopping: bool  # a pessoa já pediu para parar


class AssistantState(BaseModel):
    enabled: bool
    voice: bool  # dá para falar em vez de digitar
    turns: list[Turn]


class AskArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        Field(title="Mensagem"),
    ]
    # Veio da voz: um "sim" falado nunca aprova um cartão.
    spoken: bool = False


class DecideArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: int
    approve: bool


class DecideAllArgs(BaseModel):
    """Responde de uma vez a todos os cartões abertos de uma resposta."""

    model_config = ConfigDict(extra="forbid")

    turn_id: int
    approve: bool


class StopArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: int


class UndoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: int
    position: Annotated[int, Field(ge=0, description="A posição em `actions`")]
