"""A busca pelo sentido: acha "dormi mal" para quem procura "noite ruim".

Cada texto da pessoa vira uma lista de números, guardada no banco. Procurar é comparar a pergunta
com todos eles: em 5 mil textos leva uns 20 ms, e por isso não há um banco especial para isto.
"""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from itertools import batched

from jarvis.core.embedder import Embedder
from jarvis.core.module import Context
from jarvis.modules.goals.repository import GoalRepository
from jarvis.modules.learning.repository import LearningRepository
from jarvis.modules.memory.repository import MemoryRepository
from jarvis.modules.review.repository import ReviewRepository
from jarvis.modules.search.models import Hit, HitKind
from jarvis.modules.search.repository import VectorRepository
from jarvis.modules.tasks.models import TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

# Medido com 60 perguntas em português que têm resposta e 30 que não têm: acima disto vêm 46 das
# 60 respostas certas, e 5 das 30 trazem algo que não tem a ver. A tela diz "Parecido".
CLOSE = 0.34
# A IA lê o texto e descarta o que não responde: para ela, vale mostrar um pouco mais.
MAYBE = 0.26
FOUND = 5
MAX_TEXT = 2000  # letras: o começo de uma anotação longa já diz do que ela trata
BATCH = 16
PER_TURN = 64  # textos por volta em segundo plano
ON_THE_SPOT = 8  # o que acabou de ser escrito entra na hora, se for pouco


@dataclass(frozen=True)
class Writing:
    """Algo que a pessoa escreveu: o texto inteiro e como ele aparece na busca."""

    text: str
    hit: Hit


def _line(text: str, size: int = 90) -> str:
    line = " ".join(text.split())
    return line if len(line) <= size else line[:size].rsplit(" ", 1)[0] + "…"


def writings(ctx: Context) -> Iterator[Writing]:
    """Só o que ela mesma escreveu. Convites da agenda e nomes de lojas ficam de fora."""
    for note in LearningRepository(ctx.db).search([], None, -1):
        hit = Hit(
            kind=HitKind.note,
            id=note.id,
            title=note.title,
            detail=", ".join(note.tags) or None,
            date=note.date,
        )
        yield Writing("\n".join(filter(None, (note.title, ", ".join(note.tags), note.body))), hit)
    for fact in MemoryRepository(ctx.db).all():
        yield Writing(fact.text, Hit(kind=HitKind.fact, id=fact.id, title=fact.text))
    review = ReviewRepository(ctx.db)
    for day in review.search_notes([], -1):
        hit = Hit(kind=HitKind.day, id=None, title=_line(day.text), date=day.date)
        yield Writing(day.text, hit)
    for week in review.history(-1):
        if text := " · ".join(t for t in (week.learned, week.focus) if t):
            hit = Hit(kind=HitKind.week, id=None, title=_line(text), date=week.week)
            yield Writing(text, hit)
    for task in TaskRepository(ctx.db).list(TaskFilter.all, ctx.today):
        hit = Hit(
            kind=HitKind.task,
            id=task.id,
            title=task.title,
            date=task.due_date,
            time=task.due_time,
            done=task.done,
        )
        yield Writing(task.title, hit)
    for goal in GoalRepository(ctx.db).all():
        done = goal.done_on is not None
        hit = Hit(kind=HitKind.goal, id=goal.id, title=goal.title, date=goal.due, done=done)
        yield Writing("\n".join(filter(None, (goal.title, goal.why))), hit)


class Meaning:
    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder

    @property
    def ready(self) -> bool:
        return self._embedder.ready

    def _key(self, text: str) -> str:
        return sha256(f"{self._embedder.name}\n{text}".encode()).hexdigest()

    def _by_key(self, ctx: Context) -> dict[str, Writing]:
        """O mesmo texto entra uma vez só: "Regar as plantas", feita vinte vezes, é um achado. Vale
        a primeira da lista, que nas tarefas é a que está em aberto."""
        found: dict[str, Writing] = {}
        for writing in writings(ctx):
            found.setdefault(self._key(writing.text[:MAX_TEXT]), writing)
        return found

    def _learn(self, ctx: Context, current: dict[str, Writing], limit: int) -> None:
        repo = VectorRepository(ctx.db)
        known = repo.known()
        if gone := known - current.keys():  # apagado ou reescrito: não fica nem o rastro
            repo.remove(gone)
        missing = [key for key in current if key not in known][:limit]
        for keys in batched(missing, BATCH, strict=False):
            vectors = self._embedder.texts([current[key].text[:MAX_TEXT] for key in keys])
            repo.add(dict(zip(keys, vectors, strict=True)))

    def keep_up(self, ctx: Context) -> None:
        """Em segundo plano: aprende o que é novo e esquece o que foi apagado."""
        self._learn(ctx, self._by_key(ctx), PER_TURN)
        if not self._embedder.ready:  # nada novo para aprender: confere se ele responde
            self._embedder.question("oi")

    def near(self, ctx: Context, text: str) -> list[tuple[Writing, float]]:
        """Os mais parecidos com o que se procura, e quanto, do mais perto ao mais longe."""
        current = self._by_key(ctx)
        self._learn(ctx, current, ON_THE_SPOT)
        asked = self._embedder.question(text)
        scores = {
            key: math.sumprod(asked, vector)
            for key, vector in VectorRepository(ctx.db).all().items()
            if key in current
        }
        best = sorted(scores, key=lambda key: -scores[key])[:FOUND]
        return [(current[key], scores[key]) for key in best if scores[key] >= MAYBE]
