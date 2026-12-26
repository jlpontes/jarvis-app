"""Busca em tudo. FIXED_NOW é terça-feira, 17/11/2026."""

import time
from datetime import date
from typing import Any

from jarvis.core.database import Database
from jarvis.modules.search.module import snippet
from tests.conftest import Dispatch


def find(dispatch: Dispatch, text: str) -> list[Any]:
    response = dispatch("busca", "tudo", text=text)
    assert response.ok, response.message
    hits: list[Any] = response.data or []
    return hits


def test_finds_everything_without_accents(dispatch: Dispatch) -> None:
    dispatch("tarefas", "add", title="Marcar revisão do CÂMBIO")
    dispatch("agenda", "criar", title="Oficina: câmbio", date="2026-11-20", start_time="09:00")
    dispatch("financas", "add", amount="300", description="Óleo do câmbio", category="Carro")
    dispatch("aprendizado", "anotar", title="Trocar o óleo do câmbio a cada 60 mil km")
    dispatch("revisao", "anotar", text="Levei o carro para ver o câmbio")
    hits = find(dispatch, "cambio")
    assert [h.kind for h in hits] == ["task", "event", "money", "note", "day"]
    assert (hits[1].date, hits[1].time) == (date(2026, 11, 20), "09:00")
    assert hits[2].amount_cents == -30000
    # Todas as palavras precisam aparecer; a categoria também conta.
    assert [h.kind for h in find(dispatch, "OLEO  carro")] == ["money"]
    assert find(dispatch, "%") == [] and find(dispatch, "nada disso") == []
    assert not dispatch("busca", "tudo", text="  ").ok


def test_pending_tasks_come_first(dispatch: Dispatch) -> None:
    for title in ("Livro A", "Livro B", "Livro C"):
        dispatch("tarefas", "add", title=title)
    dispatch("tarefas", "feito", id=3)
    assert [(h.id, h.done) for h in find(dispatch, "livro")] == [
        (2, False),
        (1, False),
        (3, True),
    ]


def test_a_weekly_event_shows_once_on_its_next_day(dispatch: Dispatch) -> None:
    dispatch("agenda", "criar", title="Aula de redes", date="2026-08-06", weekly=True)
    dispatch(
        "agenda",
        "criar",
        title="Aula de lógica",
        date="2026-03-02",
        weekly=True,
        until="2026-06-30",
    )
    hits = find(dispatch, "aula")
    # Quinta que vem; e a última segunda antes de 30/06.
    assert [(h.title, h.date) for h in hits] == [
        ("Aula de redes", date(2026, 11, 19)),
        ("Aula de lógica", date(2026, 6, 29)),
    ]


def test_snippet_shows_the_words_in_context() -> None:
    text = "palavra " * 30 + "o câmbio quebrou " + "outra " * 30
    piece = snippet(text, ["cambio"])
    assert "câmbio quebrou" in piece and piece.startswith("…") and piece.endswith("…")
    assert len(piece) <= 92
    assert snippet("curto\n texto", ["x"]) == "curto texto"


def test_years_of_data_stay_fast(dispatch: Dispatch, db: Database) -> None:
    with db.transaction():
        for i in range(10_000):
            db.execute(
                "INSERT INTO transactions (kind, amount_cents, description, category, date,"
                " created_at) VALUES ('expense', 100, ?, 'Alimentação', '2026-01-01', ?)",
                (f"Almoço número {i}", "2026-01-01T00:00:00Z"),
            )
    started = time.perf_counter()
    assert len(find(dispatch, "almoco 9999")) == 1
    assert time.perf_counter() - started < 1
