"""Módulo "busca": procura em tudo o que a pessoa guardou, pelas palavras e pelo sentido."""

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.embedder import Embedder
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.agenda.module import search_events
from jarvis.modules.finance.models import Kind, Transaction
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.goals.repository import GoalRepository
from jarvis.modules.learning.repository import LearningRepository
from jarvis.modules.memory.repository import MemoryRepository
from jarvis.modules.review.repository import ReviewRepository
from jarvis.modules.search import migrations
from jarvis.modules.search.meaning import CLOSE, Meaning
from jarvis.modules.search.models import FindArgs, Hit, HitKind
from jarvis.modules.tasks.repository import TaskRepository

PER_KIND = 5
MAX_WORDS = 8
SNIPPET = 90
SHOWN_TO_AI = 600  # letras de cada achado
_KINDS = {
    HitKind.task: "Tarefa",
    HitKind.goal: "Meta",
    HitKind.note: "Anotação",
    HitKind.fact: "Memória",
    HitKind.day: "Diário",
    HitKind.week: "Revisão da semana",
}


def snippet(text: str, words: list[str]) -> str:
    """O pedaço do texto em volta da primeira palavra achada, numa linha."""
    line = " ".join(text.split())
    if len(line) <= SNIPPET:
        return line
    # `plain` pode mudar o tamanho (um acento solto some), então a posição é aproximada.
    found = [at for word in words if (at := plain(line).find(word)) >= 0]
    start = max(0, min(found, default=0) - SNIPPET // 3)
    if start > 0:  # começa numa palavra inteira
        start = line.find(" ", start) + 1
    piece = line[start : start + SNIPPET].strip()
    return ("…" if start else "") + piece + ("…" if start + SNIPPET < len(line) else "")


def _signed(item: Transaction) -> int:
    return item.amount_cents if item.kind is Kind.income else -item.amount_cents


class SearchModule(Module):
    name = "busca"

    def __init__(self, embedder: Embedder | None = None) -> None:
        self._meaning = Meaning(embedder) if embedder else None

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def available(self) -> bool:
        """Para a IA, só existe a busca pelo sentido, e só com o modelo dela respondendo."""
        return self._meaning is not None and self._meaning.ready

    def keep_up(self, ctx: Context) -> None:
        """Em segundo plano: deixa a busca pelo sentido em dia com o que foi escrito."""
        if self._meaning is None:
            return
        try:
            self._meaning.keep_up(ctx)
        except JarvisError:  # sem o modelo, o resto da busca continua; já foi para o log
            return

    @action(
        "tudo",
        "Procura em tarefas, metas, agenda, finanças, memória, aprendizado e diário",
        args=FindArgs,
        result=list[Hit],
        text_arg="text",
        needs_ok=False,
        reads=True,
        for_ai=False,  # a IA já tem a busca de cada módulo
    )
    def tudo(self, ctx: Context, args: FindArgs) -> Response[list[Hit]]:
        words = plain(args.text).split()[:MAX_WORDS]
        hits = [
            *self._tasks(ctx, words),
            *self._goals(ctx, words),
            *self._events(ctx, words),
            *self._money(ctx, words),
            *self._facts(ctx, words),
            *self._notes(ctx, words),
            *self._diary(ctx, words),
        ]
        lines = [f"{h.date:%d/%m/%Y} {h.title}" if h.date else h.title for h in hits]
        return Response.success("\n".join(lines) or "Nada encontrado.", hits)

    @action(
        "sentido",
        "Procura pelo SENTIDO no diário, nas anotações, na memória, nas tarefas e nas metas,"
        " quando as palavras podem ser outras: “quando foi que dormi mal?”, “o que escrevi sobre"
        " ansiedade?”",
        args=FindArgs,
        result=list[Hit],
        text_arg="text",
        needs_ok=False,
        reads=True,
    )
    def sentido(self, ctx: Context, args: FindArgs) -> Response[list[Hit]]:
        try:
            found = self._meaning.near(ctx, args.text) if self._meaning else []
        except JarvisError:
            found = []
        if not found:
            return Response.success("Nada parecido com isso.", [])
        lines = ["Os textos mais parecidos. Podem não responder: use só o que responde."]
        for writing, _ in found:
            hit = writing.hit
            when = f", {hit.date:%d/%m/%Y}" if hit.date else ""
            done = ", concluída" if hit.done else ""
            lines.append(f"- {_KINDS[hit.kind]}{when}{done}: {writing.text[:SHOWN_TO_AI]}")
        close = [writing.hit for writing, score in found if score >= CLOSE]
        return Response.success("\n".join(lines), close)

    @staticmethod
    def _tasks(ctx: Context, words: list[str]) -> list[Hit]:
        return [
            Hit(
                kind=HitKind.task,
                id=task.id,
                title=task.title,
                date=task.due_date,
                time=task.due_time,
                done=task.done,
            )
            for task in TaskRepository(ctx.db).search(words, PER_KIND)
        ]

    @staticmethod
    def _goals(ctx: Context, words: list[str]) -> list[Hit]:
        return [
            Hit(kind=HitKind.goal, id=g.id, title=g.title, date=g.due, done=g.done_on is not None)
            for g in GoalRepository(ctx.db).search(words, PER_KIND)
        ]

    @staticmethod
    def _events(ctx: Context, words: list[str]) -> list[Hit]:
        return [
            Hit(
                kind=HitKind.event,
                id=event.id,
                title=event.title,
                detail=event.place,
                date=event.date,
                time=event.start_time,
            )
            for event in search_events(ctx, words, PER_KIND)
        ]

    @staticmethod
    def _money(ctx: Context, words: list[str]) -> list[Hit]:
        return [
            Hit(
                kind=HitKind.money,
                id=item.id,
                title=item.description,
                detail=item.category,
                date=item.date,
                amount_cents=_signed(item),
            )
            for item in TransactionRepository(ctx.db).search(words, PER_KIND)
        ]

    @staticmethod
    def _facts(ctx: Context, words: list[str]) -> list[Hit]:
        return [
            Hit(kind=HitKind.fact, id=fact.id, title=fact.text)
            for fact in MemoryRepository(ctx.db).containing(words, PER_KIND)
        ]

    @staticmethod
    def _notes(ctx: Context, words: list[str]) -> list[Hit]:
        return [
            Hit(
                kind=HitKind.note,
                id=note.id,
                title=note.title,
                detail=", ".join(note.tags) or None,
                date=note.date,
            )
            for note in LearningRepository(ctx.db).containing(words, PER_KIND)
        ]

    @staticmethod
    def _diary(ctx: Context, words: list[str]) -> list[Hit]:
        repo = ReviewRepository(ctx.db)
        days = [
            Hit(kind=HitKind.day, id=None, title=snippet(note.text, words), date=note.date)
            for note in repo.search_notes(words, PER_KIND)
        ]
        weeks = [
            Hit(
                kind=HitKind.week,
                id=None,
                title=snippet(" · ".join(t for t in (week.learned, week.focus) if t), words),
                date=week.week,
            )
            for week in repo.search_reviews(words, PER_KIND)
        ]
        return [*days, *weeks]
