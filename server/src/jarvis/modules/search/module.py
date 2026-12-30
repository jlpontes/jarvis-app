"""Módulo "busca": procura em tudo o que a pessoa guardou, de uma vez só."""

from jarvis.core.command import Response
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.agenda.module import search_events
from jarvis.modules.finance.models import Kind, Transaction
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.goals.repository import GoalRepository
from jarvis.modules.learning.repository import LearningRepository
from jarvis.modules.memory.repository import MemoryRepository
from jarvis.modules.review.repository import ReviewRepository
from jarvis.modules.search.models import FindArgs, Hit, HitKind
from jarvis.modules.tasks.repository import TaskRepository

PER_KIND = 5
MAX_WORDS = 8
SNIPPET = 90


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
