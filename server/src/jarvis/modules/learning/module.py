"""Módulo "aprendizado": o que a pessoa aprendeu, com busca e lembretes espaçados."""

import re
from datetime import date, timedelta
from typing import Any

from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.core.text import plain
from jarvis.modules.learning import migrations
from jarvis.modules.learning.models import (
    IdArgs,
    Library,
    NoArgs,
    Note,
    NoteKind,
    RecallArgs,
    SaveArgs,
    SearchArgs,
    WriteArgs,
)
from jarvis.modules.learning.privacy import looks_private
from jarvis.modules.learning.repository import LearningRepository

# Dias até a nota voltar, a cada vez que a pessoa lembra. Depois do último, ela já ficou.
INTERVALS = [2, 7, 21, 60, 150]
SHOWN = 100
_SHOWN_TO_AI = 6
_COMMON = set(
    "que com por uma uns das dos nas nos para como sobre meu minha qual quais era foi faz fazer"  # noqa: SIM905
    " faco sei aprendi anotei mesmo isso esse essa".split()
)


def _words(text: str) -> list[str]:
    found = [w for w in re.findall(r"\w{2,}", plain(text)) if w not in _COMMON]
    return list(dict.fromkeys(found))[:12]


def _refuse_private(text: str) -> None:
    if found := looks_private(text):
        raise JarvisError(
            f"Isto parece ter {found}. O diário é pessoal: escreva a ideia sem dados da empresa"
            " nem segredos."
        )


class LearningModule(Module):
    name = "aprendizado"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    @staticmethod
    def _get(ctx: Context, note_id: int) -> Note:
        note = LearningRepository(ctx.db).find(note_id)
        if note is None:
            raise JarvisError(f"Anotação #{note_id} não encontrada.")
        return note

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if action != "anotar":
            return None
        return lambda made: Command(module=self.name, action="remover", args={"id": made.id})

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        note = LearningRepository(ctx.db).find(int(str(undo.args["id"])))
        return note.model_dump(mode="json") if note else None

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        return self._get(ctx, args.id).title if isinstance(args, IdArgs) else None

    def ai_context(self, ctx: Context) -> str | None:
        tags = LearningRepository(ctx.db).tags()[:20]
        return f"Assuntos do diário de aprendizado: {', '.join(tags)}" if tags else None

    @action(
        "anotar",
        'Guarda algo que a pessoa aprendeu ("aprendi que...") no diário de aprendizado',
        args=WriteArgs,
        result=Note,
        text_arg="title",
        needs_ok=False,
    )
    def anotar(self, ctx: Context, args: WriteArgs) -> Response[Note]:
        return self.salvar(ctx, SaveArgs(title=args.title, body=args.body, tags=args.tags))

    @action(
        "salvar",
        "Cria ou edita uma anotação",
        args=SaveArgs,
        result=Note,
        for_ai=False,
    )
    def salvar(self, ctx: Context, args: SaveArgs) -> Response[Note]:
        if not args.checked:
            _refuse_private(f"{args.title}\n{args.body}")
        repo = LearningRepository(ctx.db)
        with ctx.db.transaction():
            old = self._get(ctx, args.id) if args.id else None
            first = ctx.today + timedelta(days=INTERVALS[0])
            note = Note(
                id=old.id if old else 0,
                kind=args.kind,
                title=args.title,
                body=args.body,
                tags=args.tags,
                date=old.date if old else ctx.today,
                next_recall=((old.next_recall if old else None) or first) if args.recall else None,
            )
            note = note.model_copy(update={"id": repo.save(note, ctx.now)})
        what = "Passo a passo guardado" if args.kind is NoteKind.guide else "Aprendizado guardado"
        return Response.success(f"{'Anotação corrigida' if old else what}: {note.title}", note)

    @action(
        "buscar",
        "Procura no que a pessoa anotou que aprendeu, incluindo os passo a passo dela",
        args=SearchArgs,
        result=Library,
        text_arg="text",
        needs_ok=False,
        reads=True,
    )
    def buscar(self, ctx: Context, args: SearchArgs) -> Response[Library]:
        repo = LearningRepository(ctx.db)
        notes = repo.search(_words(args.text), args.tag, SHOWN)
        library = Library(notes=notes, tags=repo.tags(), total=repo.total())
        lines = [
            f"#{n.id} {n.date:%d/%m/%Y} {n.title}" + (f"\n{n.body[:1500]}" if n.body else "")
            for n in notes[:_SHOWN_TO_AI]
        ]
        return Response.success("\n\n".join(lines) or "Nada anotado sobre isso.", library)

    @action("remover", "Apaga uma anotação do diário de aprendizado", args=IdArgs, result=Note)
    def remover(self, ctx: Context, args: IdArgs) -> Response[Note]:
        note = self._get(ctx, args.id)
        LearningRepository(ctx.db).remove(note.id)
        return Response.success(f"Anotação apagada: {note.title}", note)

    @action(
        "relembrar",
        "A anotação que volta hoje, se houver",
        args=NoArgs,
        result=list[Note],
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def relembrar(self, ctx: Context, args: NoArgs) -> Response[list[Note]]:
        """Lista de zero ou uma. Depois de uma por dia, o resto espera o dia seguinte."""
        repo = LearningRepository(ctx.db)
        note = None if repo.recalled_on(ctx.today) else repo.to_recall(ctx.today)
        return Response.success(
            note.title if note else "Nada para relembrar.", [note] if note else []
        )

    @action(
        "relembrei",
        "Registra se a pessoa lembrou da anotação e marca a próxima volta",
        args=RecallArgs,
        result=Note,
        for_ai=False,
    )
    def relembrei(self, ctx: Context, args: RecallArgs) -> Response[Note]:
        repo = LearningRepository(ctx.db)
        with ctx.db.transaction():
            note = self._get(ctx, args.id)
            if note.next_recall is None or note.next_recall > ctx.today:
                return Response.success("Essa já foi respondida.", note)  # dois toques
            step = repo.step(args.id) + 1 if args.remembered else 0
            back = self._back_on(ctx.today, step)
            repo.set_step(args.id, step, back)
            repo.mark_recalled(ctx.today)
        text = f"Volta em {back:%d/%m}." if back else "Essa já é sua."
        return Response.success(text, self._get(ctx, args.id))

    @staticmethod
    def _back_on(today: date, step: int) -> date | None:
        return today + timedelta(days=INTERVALS[step]) if step < len(INTERVALS) else None
