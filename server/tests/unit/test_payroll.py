"""Salário: do bruto e das horas ao líquido. FIXED_NOW é 17/11/2026. Valores inventados.

As contas esperadas foram feitas à mão com as tabelas oficiais de 2026.
"""

from typing import Any

import pytest

from jarvis.modules.payroll.models import MonthArgs, Paycheck, Payroll, TermsArgs, minutes_of
from jarvis.modules.payroll.rules import expected_minutes, income_tax, inss, table_for
from tests.conftest import Dispatch

T = table_for(2026)


def ok(dispatch: Dispatch, action: str, **args: Any) -> Payroll:
    response = dispatch("salario", action, **args)
    assert response.ok and response.data is not None, response.message
    return response.data


def now(data: Payroll) -> Paycheck:
    assert data.current is not None
    return data.current


def lines(data: Payroll) -> dict[str, int]:
    return {line.kind.value: line.amount_cents for line in now(data).lines}


@pytest.mark.parametrize(
    ("earned", "expected"),
    [
        (1621_00, 121_58),
        (3000_00, 248_60),
        (8000_00, 921_51),
        (8475_55, 988_09),
        (20000_00, 988_09),
    ],
)
def test_social_security_grows_by_bands_up_to_the_ceiling(earned: int, expected: int) -> None:
    assert inss(earned, T) == expected


@pytest.mark.parametrize(
    ("earned", "deductions", "dependents", "expected"),
    [
        (5000_00, 501_51, 0, 0),  # isento
        (8000_00, 921_51, 0, 1037_85),  # 7.078,49 x 27,5% - 908,73
        (8000_00, 921_51, 2, 933_58),
        (8000_00, 100_00, 0, 1124_29),  # o desconto simplificado, 607,20, vale mais
        # 6.000 - 641,51 = 5.358,49 → 564,85, menos a redução 978,62 - 0,133145 x 6.000 = 179,75
        (6000_00, 641_51, 0, 385_10),
        (7350_00, 830_51, 0, 884_13),  # a redução termina aqui, em um centavo
    ],
)
def test_income_tax(earned: int, deductions: int, dependents: int, expected: int) -> None:
    assert income_tax(earned, deductions, dependents, T) == expected


def test_expected_hours_skip_weekends_and_holidays() -> None:
    # Novembro de 2026: 21 dias de semana, menos Finados (2) e Consciência Negra (20).
    assert expected_minutes("2026-11", 40) == 19 * 8 * 60


def test_from_gross_to_net(dispatch: Dispatch) -> None:
    assert ok(dispatch, "ver").current is None
    data = ok(dispatch, "definir", gross="8.000,00", weekly_hours=40, pension_percent=5, other=150)
    assert now(data).hour_cents == 40_00
    # Base do imposto: 8.000 - 921,51 - 400 = 6.678,49 → 927,85
    assert lines(data) == {
        "gross": 8000_00, "inss": -921_51, "pension": -400_00, "tax": -927_85, "other": -150_00,
    }  # fmt: skip
    assert now(data).net_cents == now(data).usual_net_cents == 5600_64


def test_extra_hours_raise_and_missing_hours_lower(dispatch: Dispatch) -> None:
    ok(dispatch, "definir", gross=8000, weekly_hours=40)
    data = ok(dispatch, "mes", worked="162:00", special=4, expected=152)
    # 6 h a 60 = 360; 4 h a 80 = 320; descanso: 680 x 8 (5 domingos e 3 feriados,
    # um deles num domingo: 7) / 23
    assert now(data).balance_minutes == 600
    found = lines(data)
    assert (found["extra"], found["special"]) == (360_00, 320_00)
    assert found["rest"] == round(680_00 * 7 / 23)
    assert now(data).net_cents > now(data).usual_net_cents
    data = ok(dispatch, "mes", worked=142, special=None)
    assert lines(data)["missing"] == -400_00 and "extra" not in lines(data)
    assert lines(data)["inss"] == -865_51  # sobre 7.600


def test_a_bank_of_hours_does_not_change_the_pay(dispatch: Dispatch) -> None:
    ok(dispatch, "definir", gross=8000, weekly_hours=40, pays_extra=False)
    data = ok(dispatch, "mes", worked="160h30")
    assert now(data).balance_minutes == 8 * 60 + 30
    assert now(data).net_cents == now(data).usual_net_cents
    assert "banco de horas" in dispatch("salario", "ver").message


def test_the_real_value_stays_beside_the_estimate(dispatch: Dispatch) -> None:
    ok(dispatch, "definir", gross=8000, weekly_hours=40)
    data = ok(dispatch, "mes", month="2026-10", actual="6.000,00")
    paid = now(data)
    assert (paid.actual_cents, paid.net_cents) == (6000_00, 6040_64)
    assert [(p.month, p.actual_cents, p.net_cents) for p in data.paid] == [
        ("2026-10", 6000_00, 6040_64)
    ]
    assert "REAL" in dispatch("salario", "ver", month="2026-10").message
    # As horas não apagam o valor real; null, sim.
    assert now(ok(dispatch, "mes", month="2026-10", worked=170)).actual_cents == 6000_00
    assert ok(dispatch, "mes", month="2026-10", actual=None).paid == []
    assert dispatch("financas", "listar", month="2026-10").data == []


def test_a_raise_does_not_change_the_past(dispatch: Dispatch) -> None:
    ok(dispatch, "definir", gross=8000, weekly_hours=40, pension=300, from_month="2026-09")
    data = ok(dispatch, "definir", gross=9000)
    assert now(data).terms.gross_cents == 9000_00
    assert lines(data)["pension"] == -300_00  # o resto continua
    assert now(ok(dispatch, "ver", month="2026-10")).terms.gross_cents == 8000_00
    assert lines(ok(dispatch, "definir", pension_percent=2))["pension"] == -180_00
    assert "pension" not in lines(ok(dispatch, "definir", pension=0))


def test_without_taxes_and_with_an_older_table(dispatch: Dispatch) -> None:
    data = ok(dispatch, "definir", gross=2000, weekly_hours=30, taxed=False)
    assert now(data).net_cents == 2000_00
    ok(dispatch, "definir", taxed=True)
    later = ok(dispatch, "ver", month="2030-01")
    assert now(later).table_year == 2026
    assert (
        "tabelas de INSS e imposto de 2026" in dispatch("salario", "ver", month="2030-01").message
    )


def test_finds_the_fixed_income(dispatch: Dispatch) -> None:
    dispatch("planejamento", "nova_conta", name="Salário", amount=5000, day=5, kind="income")
    data = ok(dispatch, "definir", gross=8000, weekly_hours=40)
    assert data.fixed_income is not None and data.fixed_income.amount_cents == 5000_00


def test_simulating_saves_nothing(dispatch: Dispatch) -> None:
    response = dispatch("salario", "simular", gross=8000, weekly_hours=40, pension_percent=5)
    assert response.ok and response.data is not None
    assert response.data.net_cents == 5750_64
    assert ok(dispatch, "ver").current is None


def test_the_salary_becomes_an_income_with_any_name(dispatch: Dispatch) -> None:
    sent = {"gross": 8000, "weekly_hours": 40, "day": 5, "name": "Meu trabalho"}
    first = ok(dispatch, "receita", **sent)
    assert first.fixed_income is not None
    assert first.fixed_income.name == "Meu trabalho" and first.fixed_income.day == 5
    assert first.fixed_income.amount_cents == now(first).usual_net_cents
    # Corrigir muda a mesma receita, e o que não foi dito fica como estava.
    fixed = first.fixed_income.id
    again = ok(dispatch, "receita", gross=9000, day=6, name="Meu trabalho", bill=fixed)
    assert again.fixed_income is not None and again.fixed_income.id == fixed
    assert again.fixed_income.amount_cents > first.fixed_income.amount_cents
    assert now(again).terms.weekly_hours == 40
    bills = dispatch("planejamento", "panorama", month="2026-12").data
    assert bills is not None and len(bills.bills) == 1


def test_a_refused_income_saves_neither_part(dispatch: Dispatch) -> None:
    dispatch("planejamento", "nova_conta", name="Bolsa", amount=500, day=5, kind="income")
    same = dispatch("salario", "receita", gross=8000, weekly_hours=40, day=5, name="Bolsa")
    assert not same.ok and "Já existe" in same.message
    low = dispatch("salario", "receita", gross=1000, weekly_hours=40, day=5, other=5000)
    assert not low.ok and "passam do salário" in low.message
    assert ok(dispatch, "ver").current is None


def test_a_raise_from_next_month_keeps_the_income_of_today(dispatch: Dispatch) -> None:
    before = ok(dispatch, "receita", gross=8000, weekly_hours=40, day=5)
    assert before.fixed_income is not None
    later = ok(
        dispatch, "receita", gross=9000, day=5, bill=before.fixed_income.id, from_month="2026-12"
    )
    assert later.fixed_income == before.fixed_income


def test_shows_the_pension_deposit_beside_the_payslip(dispatch: Dispatch) -> None:
    assert ok(dispatch, "ver").pension_plan is None
    dispatch("investimentos", "novo", name="Previdência", kind="pension", balance=1000)
    plan = ok(dispatch, "ver").pension_plan
    assert plan is not None and (plan.own_cents, plan.day) == (0, None)
    dispatch("investimentos", "aporte_automatico", id=plan.id, own=300, company=200, day=5)
    plan = ok(dispatch, "ver").pension_plan
    assert plan is not None and (plan.own_cents, plan.company_cents, plan.day) == (30000, 20000, 5)


@pytest.mark.parametrize(
    ("action", "args", "said"),
    [
        ("definir", {}, "salário bruto"),
        ("definir", {"gross": 8000}, "horas por semana"),
        ("mes", {"worked": 160}, "Falta o salário bruto"),
        ("mes", {}, "Diga as horas"),
        ("mes", {"worked": "160:75"}, "Horas inválidas"),
        ("definir", {"gross": 8000, "pension": 1, "pension_percent": 1}, "não os dois"),
    ],
)  # fmt: skip
def test_asks_for_what_is_missing(
    dispatch: Dispatch, action: str, args: dict[str, Any], said: str
) -> None:
    response = dispatch("salario", action, **args)
    assert not response.ok and said in response.message


@pytest.mark.parametrize(
    ("typed", "minutes"),
    [(2, 120), ("168", 10080), ("168:30", 10110), ("168h30", 10110), ("168,5", 10110), (7.5, 450)],
)
def test_hours_mean_the_same_when_read_twice(typed: object, minutes: int) -> None:
    once = MonthArgs.model_validate({"worked": typed})
    assert minutes_of(once.worked) == minutes
    assert MonthArgs.model_validate(once.model_dump(exclude_unset=True)) == once
    terms = TermsArgs.model_validate({"gross": "8.000,00", "pension_percent": "7,5", "other": "0"})
    assert TermsArgs.model_validate(terms.model_dump(exclude_unset=True)) == terms


def test_sunday_hours_are_part_of_the_hours_worked(dispatch: Dispatch) -> None:
    ok(dispatch, "definir", gross=8000, weekly_hours=40)
    assert not dispatch("salario", "mes", worked=3, special=4).ok
