"""Módulo "sugestoes": o que o Jarvis percebeu e pode resolver com um toque.

Aceitar executa os mesmos comandos das telas, todos juntos ou nenhum, e dá para desfazer.
"""

import logging
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from typing import Any

from pydantic import TypeAdapter

from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.modules.agenda.models import Event
from jarvis.modules.agenda.repository import AgendaRepository
from jarvis.modules.suggestions import migrations, money, offers
from jarvis.modules.suggestions.models import (
    DismissArgs,
    KeyArgs,
    NoArgs,
    Suggestion,
    SuggestionResult,
)
from jarvis.modules.suggestions.offers import Offer
from jarvis.modules.suggestions.repository import SuggestionRepository
from jarvis.modules.tasks.models import Task
from jarvis.modules.tasks.repository import TaskRepository

log = logging.getLogger(__name__)

type Dispatch = Callable[[Command, Context], Response[Any]]

# Na ordem em que aparecem.
SOURCES = [*offers.SOURCES, *money.SOURCES]
SHOWN = 3
LATER = timedelta(days=7)
_COMMANDS = TypeAdapter(list[Command])


class SuggestionsModule(Module):
    name = "sugestoes"

    def __init__(self, dispatch: Dispatch, first: Sequence[offers.Source] = ()) -> None:
        """`first`: fontes de quem depende do que está fora do banco, como uma pasta."""
        self._dispatch = dispatch
        self._first = first

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def _offers(self, ctx: Context) -> list[Offer]:
        silenced = SuggestionRepository(ctx.db).silenced(ctx.today)
        found: dict[str, Offer] = {}
        for source in [*self._first, *SOURCES]:
            try:
                for offer in source(ctx):
                    if offer.key not in silenced:
                        found.setdefault(offer.key, offer)
            except Exception:  # uma regra com defeito não esconde as outras
                log.exception("Falha ao procurar sugestões: %s", source)
        return list(found.values())

    def _shown(self, ctx: Context) -> list[Suggestion]:
        return [
            Suggestion(key=o.key, title=o.title, detail=o.detail, accept=o.accept, link=o.link)
            for o in self._offers(ctx)[:SHOWN]
        ]

    def _run(self, ctx: Context, commands: list[Command]) -> tuple[str, list[Command]]:
        """Todos ou nenhum. Devolve a mensagem do último e como apagar o que passou por aqui."""
        commands = [c for c in commands if not self._gone(ctx, c)]
        message, remove = "", list[Command]()
        with ctx.db.transaction():
            for command in commands:
                response = self._dispatch(command, ctx)
                if not response.ok:
                    raise JarvisError(response.message)
                message = response.message
                if isinstance(response.data, Task | Event):
                    remove.append(
                        Command(
                            module=command.module, action="remover", args={"id": response.data.id}
                        )
                    )
        return message, remove

    @staticmethod
    def _gone(ctx: Context, command: Command) -> bool:
        """O item foi apagado ou, na hora de apagar, a tarefa já estava feita: fica como está."""
        item_id = command.args.get("id")
        if not isinstance(item_id, int) or command.module not in ("tarefas", "agenda"):
            return False
        if command.module == "agenda":
            return AgendaRepository(ctx.db).find(item_id) is None
        task = TaskRepository(ctx.db).find(item_id)
        return task is None or (command.action == "remover" and task.done)

    @staticmethod
    def _changed(ctx: Context, command: Command, moved_to: date) -> bool:
        """A pessoa já mudou de novo o prazo que a sugestão tinha posto: vale o dela."""
        if (command.module, command.action) != ("tarefas", "editar"):
            return False
        task = TaskRepository(ctx.db).find(int(str(command.args.get("id"))))
        return task is not None and "due_date" in command.args and task.due_date != moved_to

    def _result(self, ctx: Context, message: str, undo: bool = False) -> Response[SuggestionResult]:
        return Response.success(message, SuggestionResult(left=self._shown(ctx), can_undo=undo))

    @action(
        "listar",
        "Sugestões do Jarvis: o que ele percebeu e pode resolver com um toque",
        args=NoArgs,
        result=list[Suggestion],
        needs_ok=False,
        reads=True,
    )
    def listar(self, ctx: Context, args: NoArgs) -> Response[list[Suggestion]]:
        shown = self._shown(ctx)
        text = "\n".join(f"- {s.title}. {s.detail}" for s in shown)
        if not shown:
            return Response.success("Nenhuma sugestão agora.", shown)
        return Response.success(f"{text}\nPara aceitar, é só tocar no cartão em Meu dia.", shown)

    @action(
        "aceitar",
        "Aceita uma sugestão",
        args=KeyArgs,
        result=SuggestionResult,
        for_ai=False,
    )
    def aceitar(self, ctx: Context, args: KeyArgs) -> Response[SuggestionResult]:
        offer = next((o for o in self._offers(ctx) if o.key == args.key), None)
        if offer is None:
            raise JarvisError("Esta sugestão não vale mais.")
        repo = SuggestionRepository(ctx.db)
        if offer.link:
            # Só abriu a tela. Resolvida lá, a sugestão some sozinha; senão, volta depois.
            repo.answer(offer.key, "later", ctx.now, until=ctx.today + timedelta(days=offer.again))
            return self._result(ctx, "Aberto.")
        with ctx.db.transaction():
            message, remove = self._run(ctx, offer.commands)
            if len(offer.commands) > 1:
                message = "Feito."
            back = remove if offer.undo_created else offer.undo
            undo = _COMMANDS.dump_json(back).decode() if back else None
            until = ctx.today + timedelta(days=offer.renews) if offer.renews else None
            repo.answer(offer.key, "accepted", ctx.now, undo=undo, until=until)
        return self._result(ctx, message, bool(back))

    @action(
        "desfazer",
        "Desfaz uma sugestão aceita, ou traz de volta uma dispensada",
        args=KeyArgs,
        result=SuggestionResult,
        for_ai=False,
    )
    def desfazer(self, ctx: Context, args: KeyArgs) -> Response[SuggestionResult]:
        repo = SuggestionRepository(ctx.db)
        answer, saved, when = repo.answered(args.key) or ("", None, ctx.now)
        if answer in ("dismissed", "later"):
            repo.forget(args.key)
            return self._result(ctx, "Voltou.")
        if saved is None:
            raise JarvisError("Não há o que desfazer.")
        with ctx.db.transaction():
            moved_to = when.astimezone(ctx.tz).date()
            back = [
                c for c in _COMMANDS.validate_json(saved) if not self._changed(ctx, c, moved_to)
            ]
            self._run(ctx, back)
            repo.answer(args.key, "later", ctx.now, until=ctx.today + LATER)
        return self._result(ctx, "Desfeito.")

    @action(
        "dispensar",
        "Deixa uma sugestão para depois, ou para nunca mais",
        args=DismissArgs,
        result=SuggestionResult,
        for_ai=False,
    )
    def dispensar(self, ctx: Context, args: DismissArgs) -> Response[SuggestionResult]:
        repo = SuggestionRepository(ctx.db)
        if args.forever:
            repo.answer(args.key, "dismissed", ctx.now)
            return self._result(ctx, "Não sugiro mais isso.", undo=True)
        repo.answer(args.key, "later", ctx.now, until=ctx.today + LATER)
        return self._result(ctx, "Fica para outro dia.", undo=True)
