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
    money(dispatch, "Mercado", 600, "2026-10-03")  # outubro é o único mês completo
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
    salary(dispatch, day=1)  # cadastrado dia 17: vale a partir de dezembro, e conta em novembro
    money(dispatch, "Salário", 3000, "2026-11-30", kind="income")
    data = look(dispatch).data
    assert [m.income_cents for m in data.months] == [300000] * 3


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
    money(dispatch, "Mercado", 300, "2026-10-03")
    money(dispatch, "Sofá (1/10)", 900, "2026-10-12")
    assert look(dispatch).data.months[1].usual_cents == 30000


def test_without_fixed_income_it_uses_the_average(dispatch: Dispatch) -> None:
    money(dispatch, "Bico", 2000, "2026-10-05", kind="income")
    money(dispatch, "Mercado", 500, "2026-10-04")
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


def statement(dispatch: Dispatch, due: str, *lines: str) -> None:
    content = base64.b64encode("\n".join(["date,title,amount", *lines]).encode()).decode()
    ok(dispatch, "faturas", "importar", name="f.csv", card="Azul", due_date=due, content=content)


def bill(dispatch: Dispatch, name: str, amount: int, day: int) -> None:
    ok(dispatch, "planejamento", "nova_conta", name=name, amount=amount, day=day)


def test_what_was_paid_before_the_bill_existed_is_not_everyday(dispatch: Dispatch) -> None:
    for month in ("08", "09", "10", "11"):
        money(dispatch, "Aluguel", 1500, f"2026-{month}-05")
    salary(dispatch, 4000)
    bill(dispatch, "Aluguel", 1500, 5)
    data = look(dispatch).data
    assert left(data.months) == [250000] * 3 and data.months[1].usual_cents == 0


def test_bills_created_after_they_are_due_count_this_month(dispatch: Dispatch) -> None:
    salary(dispatch, 3000, day=5)
    bill(dispatch, "Aluguel", 1000, 10)
    said = look(dispatch, price=100)
    assert left(said.data.months) == [200000] * 3 and said.data.verdict is Verdict.fits
    assert "Contei Salário e Aluguel também neste mês" in said.message
    # Lançado de verdade: conta o que aconteceu, uma vez só.
    money(dispatch, "Salário", 3000, "2026-11-05", kind="income")
    money(dispatch, "Pix João", 1000, "2026-11-10")
    data = look(dispatch).data
    assert left(data.months) == [200000] * 3 and data.notes == []


def test_the_first_partial_month_does_not_teach(dispatch: Dispatch) -> None:
    salary(dispatch)
    money(dispatch, "Mercado", 100, "2026-09-28")
    money(dispatch, "Mercado", 900, "2026-10-15")
    data = look(dispatch).data
    assert data.usual_months == 1 and data.months[1].usual_cents == 90000


def test_a_refund_undoes_spending_and_is_not_income(dispatch: Dispatch) -> None:
    money(dispatch, "Mercado", 600, "2026-10-02")
    money(dispatch, "Sofá", 2000, "2026-10-08")
    money(dispatch, "Estorno: Sofá", 2000, "2026-10-20", kind="income")
    assert look(dispatch, price=100).data.verdict is Verdict.unknown
    salary(dispatch)
    data = look(dispatch).data
    assert data.months[1].usual_cents == 60000 and data.months[1].income_cents == 300000


def test_a_payment_with_another_name_counts_once(dispatch: Dispatch) -> None:
    salary(dispatch)
    bill(dispatch, "Aluguel", 1500, 20)
    money(dispatch, "Pix João Silva", 1500, "2026-11-12")
    first = look(dispatch).data.months[0]
    assert (first.bills_cents, first.spent_cents, first.left_cents) == (150000, 0, 150000)


def test_a_month_without_its_statement_is_not_cheap(dispatch: Dispatch) -> None:
    salary(dispatch, 4000, day=28)
    statement(dispatch, "2026-10-08", "2026-09-02,Mercado,2700")
    statement(dispatch, "2026-11-08", "2026-10-02,Mercado,2600", "2026-10-31,Padaria,100")
    said = look(dispatch, price=2000)
    assert said.data.months[0].usual_cents == 270000 and said.data.verdict is Verdict.short
    assert "As faturas contam até 31/10" in said.message
    # O que falta do mês, dividido pelos dias que faltam: 4000 menos os 2700 de costume, mais a
    # parte desses 2700 que ainda é dos 14 dias que vêm.
    assert said.data.daily_cents == (130000 + 126000) // 14


def test_money_advanced_on_the_card_has_to_be_paid(dispatch: Dispatch) -> None:
    salary(dispatch)
    file = "date,title,amount\n2026-11-14,Loja Azul,100\n2026-11-12,Limite convertido - 1/2,400\n"
    ok(dispatch, "faturas", "importar", name="f.csv", card="Nubank", due_date="2026-12-06",
       content=base64.b64encode(file.encode()).decode())  # fmt: skip
    data = look(dispatch).data
    assert [m.installments_cents for m in data.months] == [40000, 40000, 0]
    assert data.months[0].left_cents == 250000
