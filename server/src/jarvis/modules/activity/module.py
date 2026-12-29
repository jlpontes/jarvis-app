"""Módulo "atividade": mostra o que mudou no Jarvis e por onde o pedido chegou."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from jarvis.core import activity
from jarvis.core.activity import Activity, Source
from jarvis.core.command import Response
from jarvis.core.module import Context, Module, action


class ListArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: Annotated[int, Field(title="Quantos", ge=1, le=200)] = 50
    before: Annotated[int | None, Field(title="Antes do id", gt=0)] = None
    source: Annotated[Source | None, Field(title="Por onde")] = None


class ActivityModule(Module):
    name = "atividade"

    @action(
        "listar",
        "O que mudou no Jarvis, do mais novo para o mais antigo, e por onde o pedido chegou",
        args=ListArgs,
        result=list[Activity],
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def listar(self, ctx: Context, args: ListArgs) -> Response[list[Activity]]:
        found = activity.latest(ctx.db, args.limit, args.before, args.source)
        lines = [f"{a.at.astimezone(ctx.tz):%d/%m %H:%M}  {a.summary}" for a in found]
        return Response.success("\n".join(lines) or "Nada mudou ainda.", found)
