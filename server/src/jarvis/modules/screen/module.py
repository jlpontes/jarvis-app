"""Módulo "tela": os blocos a mais em Meu dia e a ordem deles.

Fica no servidor, e não no navegador, para o celular e o computador mostrarem a mesma coisa.
Sem escolha nenhuma, a tela continua só com o dia e o dinheiro.
"""

from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.module import Context, Module, action
from jarvis.modules.screen import migrations


class Block(StrEnum):
    habits = "habits"
    agenda = "agenda"
    north = "north"
    recall = "recall"
    categories = "categories"
    months = "months"
    investments = "investments"
    freedom = "freedom"
    goals = "goals"


class Screen(BaseModel):
    blocks: list[Block]


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScreenArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    blocks: Annotated[list[Block], Field(title="Blocos, na ordem", max_length=len(Block))]

    @field_validator("blocks")
    @classmethod
    def _once_each(cls, blocks: list[Block]) -> list[Block]:
        if len(set(blocks)) != len(blocks):
            raise ValueError("Cada bloco aparece uma vez só.")
        return blocks


def chosen(db: Database) -> list[Block]:
    rows = db.query("SELECT block FROM screen_blocks ORDER BY position")
    known = {block.value for block in Block}  # um bloco que saiu do app não derruba a tela
    return [Block(row["block"]) for row in rows if row["block"] in known]


class ScreenModule(Module):
    name = "tela"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        return None

    @action(
        "ver",
        "Os blocos que a pessoa escolheu para Meu dia",
        args=NoArgs,
        result=Screen,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def ver(self, ctx: Context, args: NoArgs) -> Response[Screen]:
        screen = Screen(blocks=chosen(ctx.db))
        return Response.success(f"{len(screen.blocks)} blocos escolhidos.", screen)

    @action(
        "guardar",
        "Guarda os blocos de Meu dia, na ordem recebida",
        args=ScreenArgs,
        result=Screen,
        needs_ok=False,
        for_ai=False,
    )
    def guardar(self, ctx: Context, args: ScreenArgs) -> Response[Screen]:
        with ctx.db.transaction():
            ctx.db.execute("DELETE FROM screen_blocks")
            for position, block in enumerate(args.blocks):
                ctx.db.execute(
                    "INSERT INTO screen_blocks (position, block) VALUES (?, ?)", (position, block)
                )
        return Response.success("Meu dia ficou do seu jeito.", Screen(blocks=args.blocks))
