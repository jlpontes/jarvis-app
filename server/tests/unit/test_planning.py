"""Planejamento: orçamentos, contas fixas e liberdade. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import date
from typing import Any

import pytest

from jarvis.modules.planning.plan import day_in, shift
from tests.conftest import Dispatch


def ok(dispatch: Dispatch, action: str, module: str = "planejamento", **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def money(dispatch: Dispatch, amount: float, day: str, kind: str = "expense", **more: Any) -> int:
    args = {"description": "Algo", "amount": amount, "date": day, "kind": kind, **more}
    return ok(dispatch, "add", "financas", **args).data.id


def test_months_and_short_months() -> None:
    assert shift("2026-01", -1) == "2025-12" and shift("2026-12", 1) == "2027-01"
    assert day_in("2027-02", 31) == date(2027, 2, 28)


def test_budget_follows_the_month(dispatch: Dispatch) -> None:
    money(dispatch, 80, "2026-11-10", category="lazer")
    ok(dispatch, "definir_orcamento", category="Lazer", limit="100")
    budget = ok(dispatch, "panorama").data.budgets[0]
    assert (budget.category, budget.spent_cents, budget.limit_cents) == ("lazer", 8000, 10000)
    money(dispatch, 50, "2026-11-11", category="lazer")
    assert "passou R$ 30,00" in ok(dispatch, "panorama").message
    assert ok(dispatch, "definir_orcamento", category="lazer", limit=None).data.budgets == []


def test_bill_is_paid_once_and_reopens_if_the_entry_is_deleted(dispatch: Dispatch) -> None:
    data = ok(dispatch, "nova_conta", name="Internet", amount=120, day=20, category="contas").data
    assert [(b.name, b.due_date, b.paid_cents) for b in data.bills] == [
        ("Internet", date(2026, 11, 20), None)
    ]
    assert data.open_expense_cents == 12000

    paid = ok(dispatch, "pagar_conta", bill="internet", amount="125,90")
    assert paid.message == "Internet paga: R$ 125,90."
    assert paid.data.bills[0].paid_cents == 12590 and paid.data.open_expense_cents == 0
    assert "já está paga" in dispatch("planejamento", "pagar_conta", bill="1").message

    entry = ok(dispatch, "listar", "financas").data[0]
    assert (entry.description, entry.category) == ("Internet", "contas")
    ok(dispatch, "remover", "financas", id=entry.id)
    assert ok(dispatch, "panorama").data.bills[0].paid_cents is None


def test_loose_entry_with_the_same_name_counts(dispatch: Dispatch) -> None:
    ok(dispatch, "nova_conta", name="Água", amount=60, day=25)
    money(dispatch, 58, "2026-11-12", description="agua")
    assert ok(dispatch, "panorama").data.bills[0].paid_cents == 5800
    assert not dispatch("planejamento", "pagar_conta", bill="água").ok


def test_bill_registered_after_its_day_starts_next_month(dispatch: Dispatch) -> None:
    created = ok(dispatch, "nova_conta", name="Aluguel", amount=1000, day=5)
    assert "a partir de 12/2026" in created.message and created.data.bills == []
    assert ok(dispatch, "em_aberto").data == []
    assert len(ok(dispatch, "panorama", month="2026-12").data.bills) == 1
    assert (
        "Já existe"
        in dispatch("planejamento", "nova_conta", name="aluguel", amount=1, day=1).message
    )


def test_open_bills_are_the_near_ones(dispatch: Dispatch) -> None:
    ok(dispatch, "nova_conta", name="Luz", amount=90, day=20)
    ok(dispatch, "nova_conta", name="Cartão", amount=500, day=28)
    ok(dispatch, "nova_conta", name="Salário", amount=3000, day=18, kind="income")
    assert [b.name for b in ok(dispatch, "em_aberto").data] == ["Luz"]
    summary = ok(dispatch, "resumo", "avisos")
    assert [b.name for b in summary.data.bills] == ["Luz"] and "Luz: R$ 90,00" in summary.message


def test_edit_and_close_a_bill(dispatch: Dispatch) -> None:
    ok(dispatch, "nova_conta", name="Streaming", amount=30, day=20)
    ok(dispatch, "nova_conta", name="Streaming de música", amount=20, day=21)
    edited = ok(dispatch, "editar_conta", id=1, name="Filmes", amount=35, day=31).data
    assert [(b.name, b.due_date.day) for b in edited.bills] == [
        ("Streaming de música", 21),
        ("Filmes", 30),
    ]
    assert not dispatch("planejamento", "editar_conta", id=2, name="filmes", amount=1, day=1).ok
    assert [b.name for b in ok(dispatch, "encerrar_conta", bill="musica").data.bills] == ["Filmes"]
    assert "não encontrada" in dispatch("planejamento", "pagar_conta", bill="gás").message


def test_compares_with_the_same_day_before(dispatch: Dispatch) -> None:
    money(dispatch, 100, "2026-10-17")
    money(dispatch, 900, "2026-10-18")
    assert ok(dispatch, "panorama").data.before_cents == 10000
    assert ok(dispatch, "panorama", month="2026-11").data.before_cents == 10000
    money(dispatch, 1, "2026-09-30")
    assert ok(dispatch, "panorama", month="2026-10").data.before_cents == 100  # mês fechado: todo


def test_freedom_uses_only_complete_months(dispatch: Dispatch) -> None:
    ok(dispatch, "atualizar_liberdade", reserve="9.000", goal_months=6)
    data = ok(dispatch, "panorama").data.freedom
    assert data.reserve_cents == 900_000 and data.months is None  # sem custo, sem conta inventada

    for month, spent in (("09", 1800), ("10", 2200)):
        money(dispatch, 3000, f"2026-{month}-05", "income")
        money(dispatch, spent, f"2026-{month}-10")
    money(dispatch, 50, "2026-11-10")  # o mês corrente não entra
    data = ok(dispatch, "panorama").data
    free = data.freedom
    assert (free.cost_cents, free.cost_months, free.months) == (200_000, 2, 4.5)
    assert (free.monthly_saving_cents, free.months_to_goal) == (100_000, 3)
    assert [m.saved_percent for m in data.months] == [None, None, None, 40, 27, None]

    informed = ok(dispatch, "atualizar_liberdade", monthly_cost=3000).data.freedom
    assert informed.cost_informed and informed.months == 3.0 and informed.goal_months == 6
    back = ok(dispatch, "atualizar_liberdade", monthly_cost=None, reserve=0).data.freedom
    assert (back.cost_informed, back.cost_cents, back.months) == (False, 200_000, 0.0)


@pytest.mark.parametrize("args", [{}, {"reserve": -5}, {"goal_months": 0}])
def test_freedom_refuses_nonsense(dispatch: Dispatch, args: dict[str, Any]) -> None:
    assert not dispatch("planejamento", "atualizar_liberdade", **args).ok


@pytest.mark.parametrize("name", ["Tênis 1/3", "Parcela 2 do sofá", "Curso (3 de 10)"])
def test_an_installment_is_not_a_fixed_bill(dispatch: Dispatch, name: str) -> None:
    response = dispatch("planejamento", "nova_conta", name=name, amount=100, day=25)
    assert not response.ok and "Compra parcelada não é conta fixa" in response.message
