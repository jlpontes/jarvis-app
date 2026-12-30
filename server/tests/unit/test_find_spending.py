"""Perguntas de dinheiro que atravessam meses: tudo já vem somado."""

from datetime import UTC, datetime
from typing import Any

import pytest

from jarvis.modules.finance.find import says
from tests.conftest import Dispatch

NOW = datetime(2026, 12, 26, 14, tzinfo=UTC)


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, **args: Any) -> Any:
        response = dispatch(module, action, now=NOW, **args)
        assert response.ok, response.message
        return response

    return run


@pytest.fixture
def filled(ok: Any) -> Any:
    for day, name, amount in [
        ("2025-11-30", "iFood", 999),
        ("2026-09-02", "Mercado Sol", 100),
        ("2026-10-05", "iFood", 40),
        ("2026-10-20", "Farmácia Azul", 25.5),
        ("2026-11-03", "iFood", 60),
        ("2026-12-01", "iFood", 30),
        ("2026-12-02", "Drogaria Lua", 12),
    ]:
        ok("financas", "add", description=name, amount=amount, date=day)
    ok("financas", "add", description="Salário", amount=5000, kind="income", date="2026-12-05")
    return ok


def test_a_place_over_some_months(filled: Any) -> None:
    response = filled("financas", "buscar", text="ifood", start="2026-10", end="2026-12")
    data = response.data
    assert (data.total_cents, data.count) == (13000, 3)
    assert [m.total_cents for m in data.months] == [4000, 6000, 3000]
    assert data.average_cents == 5000  # dezembro ainda não acabou
    assert "outubro de 2026 a dezembro de 2026: R$ 130,00 em 3 lançamentos" in response.message
    assert "O maior: 03/11/2026 iFood: R$ 60,00" in response.message
    assert "O último: 01/12/2026 iFood: R$ 30,00" in response.message


def test_a_year_when_nobody_says_when(filled: Any) -> None:
    data = filled("financas", "buscar", text="iFood").data
    assert (data.start, data.end, data.total_cents) == ("2026-01", "2026-12", 13000)
    assert filled("financas", "buscar", text="ifood", start="2025-11").data.count == 4


def test_everything_and_the_biggest(filled: Any) -> None:
    data = filled("financas", "buscar", start="2026-09").data
    assert (data.count, data.biggest.description) == (6, "Mercado Sol")
    assert [p.name for p in data.places][:2] == ["iFood", "Mercado Sol"]
    assert filled("financas", "buscar", kind="income").data.total_cents == 500000


def test_all_is_not_a_place(filled: Any) -> None:
    for text in ("tudo", "gastos", "gasto por mês", "despesas"):
        response = filled("financas", "buscar", text=text, start="2026-09")
        assert (response.data.text, response.data.count) == (None, 6), text
    # De 1º de setembro a 26 de dezembro: o diário começou antes.
    assert "Média por dia: R$ 2,29, em 117 dias." in response.message
    assert "por dia" not in filled("financas", "buscar", text="ifood").message


def test_plural_category_and_what_is_close(filled: Any) -> None:
    assert filled("financas", "buscar", text="as farmácias").data.count == 1
    assert filled("financas", "buscar", text="saúde").data.category == "saúde"
    assert filled("financas", "buscar", text="saúde").data.total_cents == 3750
    nothing = filled("financas", "buscar", text="dentista")
    assert nothing.data.count == 0
    assert "Na categoria saúde há R$ 37,50" in nothing.message


def test_refuses_impossible_periods(dispatch: Dispatch) -> None:
    for start, end in (("2026-12", "2026-10"), ("1990-01", "2026-12")):
        assert not dispatch("financas", "buscar", now=NOW, start=start, end=end).ok


def test_a_whole_day_tells_the_month(dispatch: Dispatch) -> None:
    """Uma edição do Gemma manda "este ano" como 2026-01-01 a 2026-12-31."""
    by_day = dispatch("financas", "buscar", now=NOW, start="2026-01-01", end="2026-12-31")
    by_month = dispatch("financas", "buscar", now=NOW, start="2026-01", end="2026-12")
    assert by_day.ok and by_day.data == by_month.data
    for wrong in ("2026-12-32", "2026-13-01", "31/12/2026", "dezembro"):
        assert not dispatch("financas", "buscar", now=NOW, end=wrong).ok


def test_a_sum_is_stricter_than_a_search() -> None:
    for text, description, same in (
        ("no mercado da esquina", "Mercado Esquina 2", True),
        ("bar", "Barbearia Sol", False),
        ("bar", "Bar do Lado", True),
        ("luz", "Luz Enel", True),
        ("mercado livre", "MERCADOLIVRE*LOJA", True),
        ("ifood", "Ifd*Cantina Boa", True),
        ("farmacias", "Farmácia Azul (2/3)", True),
        ("e o", "Qualquer coisa", False),
    ):
        assert says(text, description) is same, (text, description)


def test_a_category_name_is_only_the_category(ok: Any) -> None:
    ok("financas", "add", description="Mercado Sol", amount=100, category="mercado")
    ok("financas", "add", description="Mercado Livre", amount=70, category="compras")
    assert ok("financas", "buscar", text="mercado").data.total_cents == 10000
    assert ok("financas", "buscar", text="mercado livre").data.total_cents == 7000


def test_parts_are_one_place_and_refunds_are_told(ok: Any) -> None:
    for part, day in ((1, "2026-11-10"), (2, "2026-12-10")):
        ok("financas", "add", description=f"Loja Azul ({part}/3)", amount=50, date=day)
    ok("financas", "add", description="Estorno: Loja Azul", amount=20, kind="income")
    response = ok("financas", "buscar", text="loja azul")
    assert [(p.name, p.count) for p in response.data.places] == [("Loja Azul", 2)]
    assert (response.data.total_cents, response.data.refunds_cents) == (10000, 2000)
    assert "voltaram R$ 20,00 em estornos" in response.message


def test_a_new_diary_has_no_average(ok: Any) -> None:
    ok("financas", "add", description="iFood", amount=10, date="2026-11-20")
    assert ok("financas", "buscar", text="ifood").data.average_cents is None
