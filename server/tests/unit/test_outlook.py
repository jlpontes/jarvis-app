"""O que deve sobrar e se uma compra cabe. FIXED_NOW é terça-feira, 17/11/2026: faltam 14 dias."""

import base64
from typing import Any

from jarvis.modules.outlook.models import MonthLeft, Verdict
from tests.conftest import Dispatch


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def money(dispatch: Dispatch, name: str, amount: float, day: str, kind: str = "expense") -> None:
    ok(dispatch, "financas", "add", description=name, amount=amount, date=day, kind=kind)


def salary(dispatch: Dispatch, amount: int = 3000, day: int = 25) -> None:
    ok(dispatch, "planejamento", "nova_conta", name="Salário", amount=amount, day=day,
       kind="income")  # fmt: skip


def look(dispatch: Dispatch, **args: Any) -> Any:
    return ok(dispatch, "previsao", "sobra", **args)


def left(months: list[MonthLeft]) -> list[int]:
    return [m.left_cents for m in months]


def test_without_income_there_is_no_verdict(dispatch: Dispatch) -> None:
    said = look(dispatch, price=100)
    assert said.data.verdict is Verdict.unknown and said.data.daily_cents is None
    assert "falta saber quanto entra" in said.message


def test_the_month_counts_bills_and_the_usual_spending(dispatch: Dispatch) -> None:
    salary(dispatch)
    ok(dispatch, "planejamento", "nova_conta", name="Aluguel", amount=1000, day=20)
    money(dispatch, "Mercado", 600, "2026-10-10")  # outubro é o único mês completo
    money(dispatch, "Mercado", 100, "2026-11-05")
    data = look(dispatch).data
    now, after = data.months[0], data.months[1]
    # 600 por mês, em 14 dos 30 dias: 280 ainda por gastar.
    assert (now.bills_cents, now.spent_cents, now.usual_cents) == (100000, 10000, 28000)
    assert left(data.months) == [162000, 140000, 140000]
    assert (after.income_cents, after.usual_cents) == (300000, 60000)
    assert data.verdict is None and data.usual_months == 1 and not data.income_guessed
    assert data.daily_cents == (162000 + 28000) // 14


def test_paid_bills_are_not_counted_twice(dispatch: Dispatch) -> None:
    salary(dispatch)
    ok(dispatch, "planejamento", "nova_conta", name="Aluguel", amount=1000, day=20)
    before = left(look(dispatch).data.months)
    ok(dispatch, "planejamento", "pagar_conta", bill="Aluguel")
    assert left(look(dispatch).data.months) == before == [200000] * 3


def test_a_salary_that_comes_early_stays_in_its_month(dispatch: Dispatch) -> None:
    salary(dispatch, day=1)  # cadastrado dia 17: vale a partir de dezembro
    money(dispatch, "Salário", 3000, "2026-11-30", kind="income")
    data = look(dispatch).data
    assert [m.income_cents for m in data.months] == [0, 300000, 300000]


def test_verdicts(dispatch: Dispatch) -> None:
    salary(dispatch)
    assert look(dispatch, price=1000).data.verdict is Verdict.fits
    tight = look(dispatch, price=2900)
    assert tight.data.verdict is Verdict.tight and "sobrariam só R$ 100,00" in tight.message
    short = look(dispatch, price="7.000")
    assert short.data.verdict is Verdict.short
    assert "Em 11/2026 faltariam R$ 4.000,00" in short.message
    assert (short.data.saved_by, short.data.split_in) == ("2027-01", 3)
    assert ok(dispatch, "financas", "listar").data == []  # nada foi gravado


def test_installments_spread_over_the_months(dispatch: Dispatch) -> None:
    salary(dispatch)
    data = look(dispatch, price=1000, installments=6).data
    assert [m.purchase_cents for m in data.months] == [16670, *[16666] * 5]
    assert data.months[-1].month == "2027-04" and data.verdict is Verdict.fits
    assert len(look(dispatch, price=1200, installments=24).data.months) == 24


def test_known_installments_come_from_the_statement(dispatch: Dispatch) -> None:
    salary(dispatch)
    file = "date,title,amount\n2026-11-14,Loja Azul - Parcela 1/3,500\n"
    ok(dispatch, "faturas", "importar", name="Nubank_2026-12-06.csv", card="Nubank",
       due_date="2026-12-06", content=base64.b64encode(file.encode()).decode())  # fmt: skip
    data = look(dispatch).data
    # A de novembro já virou lançamento; as outras duas vão nas faturas de janeiro e fevereiro.
    assert [m.spent_cents for m in data.months] == [50000, 0, 0]
    assert [m.installments_cents for m in data.months] == [0, 50000, 50000]
    assert left(data.months) == [250000] * 3


def test_installments_are_not_everyday_spending(dispatch: Dispatch) -> None:
    salary(dispatch)
    money(dispatch, "Mercado", 300, "2026-10-10")
    money(dispatch, "Sofá (1/10)", 900, "2026-10-12")
    assert look(dispatch).data.months[1].usual_cents == 30000


def test_without_fixed_income_it_uses_the_average(dispatch: Dispatch) -> None:
    money(dispatch, "Bico", 2000, "2026-10-05", kind="income")
    money(dispatch, "Mercado", 500, "2026-10-10")
    money(dispatch, "Bico", 400, "2026-11-05", kind="income")
    said = look(dispatch, price=100)
    assert [m.income_cents for m in said.data.months] == [200000] * 3
    assert said.data.income_guessed and "costuma entrar" in said.message


def test_in_the_first_month_what_came_in_is_the_guess(dispatch: Dispatch) -> None:
    money(dispatch, "Salário", 3000, "2026-11-05", kind="income")
    data = look(dispatch, price=600, installments=3).data
    assert [m.income_cents for m in data.months] == [300000] * 3 and data.verdict is Verdict.fits


def test_how_much_of_the_reserve(dispatch: Dispatch) -> None:
    salary(dispatch)
    ok(dispatch, "planejamento", "atualizar_liberdade", reserve=10000)
    said = look(dispatch, price=2000)
    assert said.data.reserve_percent == 20 and "20% da reserva" in said.message


def test_the_limits_are_said(dispatch: Dispatch) -> None:
    salary(dispatch)
    ok(dispatch, "planejamento", "definir_orcamento", category="mercado", limit=600)
    ok(dispatch, "planejamento", "definir_orcamento", category="lazer", limit=50)
    ok(dispatch, "financas", "add", description="Feira", amount=200, category="mercado")
    ok(dispatch, "financas", "add", description="Show", amount=80, category="lazer")
    said = look(dispatch).message
    assert "mercado, restam R$ 400,00" in said and "lazer, passou R$ 30,00" in said
