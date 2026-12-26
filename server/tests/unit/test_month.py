"""O fechamento do mês: as contas de um mês inteiro, sem comparar o que não dá para comparar."""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.conftest import Dispatch


def at(text: str) -> datetime:
    return datetime.fromisoformat(f"{text}:00-03:00").astimezone(UTC)


JANUARY = at("2027-01-02T10:00")


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, *, now: datetime = JANUARY, **args: Any) -> Any:
        response = dispatch(module, action, now=now, **args)
        assert response.ok, response.message
        return response

    return run


def spend(ok: Any, day: str, amount: float, place: str, category: str, **more: Any) -> None:
    ok("financas", "add", description=place, amount=amount, date=day, category=category, **more)


@pytest.fixture
def year(ok: Any) -> None:
    """Setembro a dezembro: comida perto de 300, e 500 em dezembro."""
    for month, food in (("09", 300), ("10", 310), ("11", 280), ("12", 500)):
        spend(ok, f"2026-{month}-02", 5000, "Salário", "salário", kind="income")
        spend(ok, f"2026-{month}-03", 1500, "Aluguel", "moradia")
        spend(ok, f"2026-{month}-10", food - 100, "Mercadinho", "mercado")
        spend(ok, f"2026-{month}-20", 100, "Mercadinho", "mercado")


def test_a_closed_month_is_compared_with_the_ones_before(ok: Any, year: None) -> None:
    data = ok("mes", "resumo").data  # dia 2: "meu mês" é o que acabou
    assert (data.month, data.partial, data.usual_months) == ("2026-12", False, 3)
    assert (data.income_cents, data.expense_cents, data.saved_percent) == (500000, 200000, 60)
    assert data.usual_expense_cents == round((180000 + 181000 + 178000) / 3)
    market = next(c for c in data.categories if c.category == "mercado")
    assert (market.total_cents, market.usual_cents) == (50000, 29667)
    (idea,) = data.ideas
    assert (idea.category, idea.limit_cents) == ("mercado", 30000)


def test_the_limit_is_not_suggested_twice(ok: Any, year: None) -> None:
    ok("planejamento", "definir_orcamento", category="mercado", limit=300)
    data = ok("mes", "resumo").data
    assert (data.ideas, data.limits, data.kept_limits) == ([], 1, 0)


def test_the_current_month_has_no_comparison(ok: Any, year: None) -> None:
    data = ok("mes", "resumo", now=at("2026-12-26T10:00")).data
    assert (data.month, data.partial) == ("2026-12", True)
    assert data.usual_expense_cents is None and not data.ideas
    assert all(c.usual_cents is None for c in data.categories)


def test_one_month_before_is_not_a_normal(ok: Any) -> None:
    spend(ok, "2026-11-01", 100, "Mercadinho", "mercado")
    spend(ok, "2026-12-01", 900, "Mercadinho", "mercado")
    data = ok("mes", "resumo").data
    assert (data.usual_months, data.usual_expense_cents, data.ideas) == (1, None, [])


def test_rent_does_not_win_the_places(ok: Any, year: None) -> None:
    ok("planejamento", "nova_conta", name="Aluguel", amount=1500, day=3, now=at("2026-12-01T10:00"))
    spend(ok, "2026-12-15", 80, "Padaria Sol", "alimentação")
    places = ok("mes", "resumo").data.places
    assert [(p.name, p.total_cents, p.count) for p in places] == [
        ("Mercadinho", 50000, 2),
        ("Padaria Sol", 8000, 1),
    ]


def test_the_routine_of_the_month(ok: Any) -> None:
    before, inside = at("2026-11-30T20:00"), at("2026-12-10T20:00")
    ok("rotina", "salvar_habito", name="Estudo", unit="minutes", north=True, now=before)
    ok("rotina", "registrar", habit="Estudo", amount=50, now=before)
    for day in ("2026-12-01", "2026-12-10"):
        ok("rotina", "registrar", habit="Estudo", amount=40, date=day, now=inside)
    ok("tarefas", "add", title="Lavar o carro", now=inside)
    ok("tarefas", "feito", id=1, now=at("2026-12-31T23:30"))  # já é janeiro em Londres
    ok("aprendizado", "anotar", title="SQL", now=inside)
    data = ok("mes", "resumo").data
    assert [(h.name, h.days, h.before) for h in data.habits] == [("Estudo", 2, 1)]
    assert (data.north_minutes, data.north_before) == (80, 50)
    assert (data.tasks_done, data.learnings, data.empty) == (1, 1, False)


def test_the_opening_balance_is_not_an_investment_of_the_month(ok: Any) -> None:
    ok("investimentos", "novo", name="CDB", kind="cdi", rate=100, balance=10000,
       now=at("2026-12-05T10:00"))  # fmt: skip
    assert ok("mes", "resumo").data.invested_cents == 0
    ok("investimentos", "movimentar", investment="CDB", kind="own", amount=500,
       now=at("2027-01-10T10:00"))  # fmt: skip
    data = ok("mes", "resumo", now=at("2027-02-01T10:00")).data
    assert (data.month, data.invested_cents) == ("2027-01", 50000)


def test_a_deposit_right_after_opening_counts(ok: Any) -> None:
    ok("investimentos", "novo", name="CDB", kind="cdi", rate=100, balance=10000,
       now=at("2026-12-05T10:00"))  # fmt: skip
    ok("investimentos", "movimentar", investment="CDB", kind="own", amount=500,
       now=at("2026-12-20T10:00"))  # fmt: skip
    assert ok("mes", "resumo", now=at("2027-01-02T10:00")).data.invested_cents == 50000


def test_the_offer_comes_in_the_first_days_and_only_with_something_to_show(ok: Any) -> None:
    def offers(day: str) -> list[Any]:
        found = ok("sugestoes", "listar", now=at(f"{day}T10:00")).data
        return [o for o in found if o.key.startswith("month:")]

    assert offers("2027-01-02") == []
    spend(ok, "2026-12-05", 40, "Padaria", "alimentação")
    (offer,) = offers("2027-01-02")
    assert (offer.title, offer.link) == ("Dezembro fechou", "/mes?mes=2026-12")
    assert offers("2027-01-08") == []


def test_words(ok: Any, year: None, dispatch: Dispatch) -> None:
    text = ok("mes", "resumo").message
    assert "Dezembro de 2026." in text and "sobraram R$ 3.000,00 (60%" in text
    assert "acima do normal" in text
    assert "Nada anotado" in ok("mes", "resumo", month="2025-03").message
    assert not dispatch("mes", "resumo", now=JANUARY, month="2027-02").ok


def test_a_deposit_dated_before_the_registration(ok: Any) -> None:
    ok("investimentos", "novo", name="CDB", kind="cdi", rate=100, balance=1000,
       now=at("2026-12-26T10:00"))  # fmt: skip
    ok("investimentos", "movimentar", investment="CDB", kind="own", amount=200,
       date="2026-12-10", now=at("2026-12-26T11:00"))  # fmt: skip
    data = ok("mes", "resumo", month="2026-12", now=at("2026-12-26T12:00")).data
    assert (data.invested_cents, data.earned_cents) == (0, 0)
