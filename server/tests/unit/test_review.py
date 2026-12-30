"""Rituais: diário e revisão da semana. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import UTC, date, datetime
from typing import Any

from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.modules.review.module import waiting_review
from jarvis.modules.review.repository import ReviewRepository
from tests.conftest import Dispatch


def ok(dispatch: Dispatch, action: str, module: str = "revisao", **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def test_day_note_adds_and_the_screen_replaces(dispatch: Dispatch) -> None:
    ok(dispatch, "anotar", text="Dia bom")
    assert ok(dispatch, "anotar", text="Terminei o trabalho").data.text == (
        "Dia bom\nTerminei o trabalho"
    )
    assert ok(dispatch, "salvar_dia", text="Só isto").data.note == "Só isto"
    assert ok(dispatch, "salvar_dia", text="  ").data.note is None
    assert not dispatch("revisao", "anotar", text="oi", date="2026-11-18").ok


def test_review_gathers_the_week_and_sets_the_next_focus(dispatch: Dispatch) -> None:
    ok(dispatch, "salvar_habito", "rotina", name="Estudo", unit="minutes", north=True)
    ok(dispatch, "corrigir", "rotina", habit="1", amount=30, date="2026-11-12")
    ok(dispatch, "corrigir", "rotina", habit="1", amount=45, date="2026-11-04")
    ok(dispatch, "anotar", text="Aprendi JCL", date="2026-11-12")

    data = ok(dispatch, "semana", date="2026-11-15").data  # domingo passado
    assert data.week.start == date(2026, 11, 9)
    assert (data.kept, data.kept_before) == (1, 1)
    assert (data.week.north.week_minutes, data.north_before) == (30, 45)
    assert [n.text for n in data.notes] == ["Aprendi JCL"]
    assert data.next_days[0].date == date(2026, 11, 16)
    assert data.done_at is None

    saved = ok(dispatch, "salvar_semana", date="2026-11-15", learned="JCL", focus="Python").data
    assert saved.done_at is not None and saved.focus == "Python"
    assert ok(dispatch, "hoje").data.focus == "Python"  # o tema vale na semana seguinte
    history = ok(dispatch, "historico")
    assert [r.week for r in history.data] == [date(2026, 11, 9)] and "JCL" in history.message
    assert not dispatch("revisao", "salvar_semana", date="2026-11-24").ok


def test_review_waits_on_sunday_and_monday_only(db: Database, settings: Settings) -> None:
    from jarvis.modules import build_registry

    build_registry().init_all(db)

    def waiting(day: int) -> date | None:
        now = datetime(2026, 11, day, 15, tzinfo=UTC)
        return waiting_review(Context.create(db, settings.zone, now))

    ending = date(2026, 11, 16)
    assert waiting(21) is None  # sábado
    assert waiting(22) == ending and waiting(23) == ending
    assert waiting(24) is None  # na terça já passou: sem cobrança
    ReviewRepository(db).save_review(ending, None, None, datetime(2026, 11, 22, 20, tzinfo=UTC))
    assert waiting(22) is None and waiting(23) is None


def test_review_shows_money_and_tasks_of_the_week(dispatch: Dispatch) -> None:
    def spend(amount: str, day: str, category: str) -> None:
        ok(
            dispatch,
            "add",
            "financas",
            kind="expense",
            amount=amount,
            description=category,
            category=category,
            date=day,
        )

    spend("100", "2026-11-09", "mercado")  # segunda
    spend("30", "2026-11-15", "lazer")  # domingo
    spend("50", "2026-11-08", "lazer")  # o domingo da semana anterior
    ok(dispatch, "add", "tarefas", title="Lavar o carro")
    monday = datetime(2026, 11, 16, 2, 30, tzinfo=UTC)  # ainda é domingo, 23:30, em São Paulo
    ok(dispatch, "feito", "tarefas", id=1, now=monday)

    found = ok(dispatch, "semana", date="2026-11-15")
    data = found.data
    assert not data.ongoing
    assert (data.facts.spent_cents, data.facts_before.spent_cents) == (130_00, 50_00)
    assert [(c.category, c.total_cents) for c in data.facts.categories] == [
        ("mercado", 100_00),
        ("lazer", 30_00),
    ]
    assert (data.facts.tasks_done, data.facts_before.tasks_done) == (1, 0)
    assert "Onde mais: mercado" in found.message and "Treinos" not in found.message
    current = ok(dispatch, "semana")
    assert current.data.ongoing and "em andamento" in current.message
    assert "na anterior" not in current.message
