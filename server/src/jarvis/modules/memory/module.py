"""Módulo "memoria": o que a pessoa pediu para o Jarvis lembrar sobre ela e a vida dela.

Só entra o que ela disse, e tudo aparece numa tela, para corrigir ou apagar.
"""

import re
from typing import Any

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.memory import migrations
from jarvis.modules.memory.models import EditArgs, Fact, IdArgs, KeepArgs, ListArgs
from jarvis.modules.memory.repository import MemoryRepository

MAX_WORDS = 8
FOUND = 50
IN_VIEW = 1500  # letras que vão em cada conversa; o resto, a IA procura
_SECRET = re.compile(
    r"\b(senhas?|pin|cvv|token|código de segurança)\b[^.;]*?(\bé(?! com\b)|:|=)\s*\S"
    r"|\b(?:\d[ -]?){15,16}\b",  # um cartão; telefone e CPF são mais curtos
    re.IGNORECASE,
)


def _refuse_secret(text: str) -> None:
    if _SECRET.search(text):
        raise JarvisError(
            "Senha e número de cartão ficam melhor num gerenciador de senhas: aqui eles iriam"
            " também para as cópias de segurança. Guarde só onde a senha está."
        )


class MemoryModule(Module):
    name = "memoria"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    @staticmethod
    def _get(ctx: Context, fact_id: int) -> Fact:
        fact = MemoryRepository(ctx.db).find(fact_id)
        if fact is None:
            raise JarvisError(f"Não há nada guardado com o número {fact_id}.")
        return fact

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        return self._get(ctx, args.id).text if isinstance(args, IdArgs | EditArgs) else None

    def ai_context(self, ctx: Context) -> str | None:
        shown: list[str] = []
        facts = MemoryRepository(ctx.db).all()
        for fact in facts:
            shown.append(f"#{fact.id} {fact.text}")
            if sum(map(len, shown)) > IN_VIEW:
                shown.pop()
                break
        if not shown:
            return None
        rest = len(facts) - len(shown)
        more = f"; e mais {rest}, que memoria_listar encontra" if rest else ""
        return f"Na memória, dito pela pessoa: {'; '.join(shown)}{more}"

    @action(
        "guardar",
        "Guarda um FATO sobre a pessoa ou a vida dela, para sempre: “a minha vaga é a 37”, “meu"
        " tênis é 42”, “prefiro estudar de manhã”. Não é tarefa nem lembrete com dia",
        args=KeepArgs,
        result=Fact,
        text_arg="text",
        needs_ok=False,
    )
    def guardar(self, ctx: Context, args: KeepArgs) -> Response[Fact]:
        _refuse_secret(args.text)
        repo = MemoryRepository(ctx.db)
        if known := repo.same(args.text):
            return Response.success(f"Isso já estava na memória: {known.text}", known)
        fact = repo.add(args.text, ctx.today)
        return Response.success(f"Guardei na memória: {fact.text}", fact)

    @action(
        "listar",
        "Procura no que a pessoa pediu para lembrar",
        args=ListArgs,
        result=list[Fact],
        text_arg="text",
        needs_ok=False,
        reads=True,
    )
    def listar(self, ctx: Context, args: ListArgs) -> Response[list[Fact]]:
        repo = MemoryRepository(ctx.db)
        words = plain(args.text).split()[:MAX_WORDS]
        facts = repo.containing(words, FOUND) if words else repo.all()
        lines = [f"#{f.id} {f.text}" for f in facts]
        empty = "Nada guardado sobre isso." if words else "A memória está vazia."
        return Response.success("\n".join(lines) or empty, facts)

    @action("editar", "Corrige algo guardado na memória", args=EditArgs, result=Fact)
    def editar(self, ctx: Context, args: EditArgs) -> Response[Fact]:
        _refuse_secret(args.text)
        fact = self._get(ctx, args.id).model_copy(update={"text": args.text, "date": ctx.today})
        MemoryRepository(ctx.db).change(fact)
        return Response.success(f"Agora sei: {fact.text}", fact)

    @action("esquecer", "Apaga algo guardado na memória", args=IdArgs, result=Fact, text_arg="id")
    def esquecer(self, ctx: Context, args: IdArgs) -> Response[Fact]:
        fact = self._get(ctx, args.id)
        MemoryRepository(ctx.db).remove(fact.id)
        return Response.success(f"Esqueci: {fact.text}", fact)
