"""Investimentos. Todos os valores são inventados. FIXED_NOW é terça-feira, 17/11/2026."""

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from jarvis.assistant.guards import doubt_about
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.investments.cdi import is_business_day, parse
from jarvis.modules.investments.fund import (
    Cdi,
    automatic,
    daily,
    income_tax,
    project,
    simulate,
)
from jarvis.modules.investments.models import (
    CorrectMoveArgs,
    InvestmentKind,
    InvestmentMoveArgs,
    InvestmentUpdateArgs,
    Move,
    MoveKind,
    NewInvestmentArgs,
    NoArgs,
    Plan,
    YieldReport,
)
from jarvis.modules.investments.module import InvestmentsModule, percent
from jarvis.modules.investments.repository import InvestmentRepository
from tests.conftest import FIXED_NOW, Dispatch

CDI = InvestmentKind.cdi
JAN = date(2026, 1, 5)
RATES = Cdi({JAN: 1365})


def ok(dispatch: Dispatch, action: str, module: str = "investimentos", **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def later(days: int) -> datetime:
    return FIXED_NOW + timedelta(days=days)


def move(day: date, kind: str, cents: int) -> Move:
    return Move(id=1, date=day, kind=MoveKind(kind), amount_cents=cents)


# --- O CDI ---


def test_banks_close_on_weekends_and_national_holidays() -> None:
    closed = ["2026-02-16", "2026-02-17", "2026-04-03", "2026-06-04", "2026-11-20", "2026-12-25"]
    assert not any(is_business_day(date.fromisoformat(d)) for d in [*closed, "2026-11-21"])
    assert is_business_day(date(2026, 2, 18)) and is_business_day(date(2026, 11, 19))


def test_reads_the_central_bank_answer() -> None:
    body = b'[{"data":"22/12/2026","valor":"13.65"},{"data":"23/12/2026","valor":"0"}]'
    assert parse(body) == {date(2026, 12, 22): 1365}


def test_inflation_may_be_negative() -> None:
    body = b'[{"data": "01/08/2026", "valor": "-0.10"}]'
    assert parse(body) == {} and parse(body, lowest=-100) == {date(2026, 8, 1): -10}


def test_the_rate_of_each_day() -> None:
    rates = Cdi({date(2026, 1, 10): 1400, date(2026, 6, 10): 1300})
    assert rates.on(date(2026, 1, 1)) == 1400  # antes da primeira conhecida
    assert rates.on(date(2026, 6, 9)) == 1400 and rates.on(date(2026, 12, 1)) == 1300


# --- As contas ---


def test_252_business_days_make_the_annual_rate() -> None:
    day, count = JAN, 0
    while count < 252:
        count += is_business_day(day)
        day += timedelta(days=1)
    result = simulate(CDI, 10_000, [move(JAN, "own", 1_000_00)], RATES, day)
    assert round(result.value) == 1_136_50
    fixed = simulate(InvestmentKind.fixed, 1000, [move(JAN, "own", 1_000_00)], Cdi({}), day)
    assert round(fixed.value) == 1_100_00


def test_part_of_the_cdi_multiplies_the_daily_rate() -> None:
    until = date(2026, 1, 6)
    result = simulate(CDI, 11_000, [move(JAN, "own", 100_000_00)], RATES, until)
    assert result.value == pytest.approx(100_000_00 * (1 + daily(1365) * 1.1))


def test_the_real_balance_wins_and_the_estimate_restarts_from_it() -> None:
    moves = [move(JAN, "own", 1_000_00), move(date(2026, 3, 2), "balance", 1_050_00)]
    at = simulate(CDI, 10_000, moves, RATES, date(2026, 3, 2))
    assert round(at.value) == 1_050_00 and at.earned == 50_00
    after = simulate(CDI, 10_000, moves, RATES, date(2026, 3, 3))
    assert after.value == pytest.approx(1_050_00 * (1 + daily(1365)))


def test_money_in_and_out_is_not_earnings() -> None:
    moves = [
        move(JAN, "own", 1_000_00),
        move(date(2026, 2, 2), "own", 500_00),
        move(date(2026, 2, 3), "company", 200_00),
        move(date(2026, 2, 4), "withdraw", 300_00),
        move(date(2026, 3, 2), "balance", 1_430_00),
    ]
    result = simulate(CDI, 10_000, moves, RATES, date(2026, 3, 2))
    assert (result.own, result.company, result.withdrawn) == (1_500_00, 200_00, 300_00)
    assert result.earned == 30_00


def test_measures_how_much_of_the_cdi_it_really_earned() -> None:
    # O dobro do CDI num período: sem taxa combinada, é essa média que passa a valer.
    until = date(2026, 3, 2)
    full = simulate(CDI, 20_000, [move(JAN, "own", 1_000_00)], RATES, until)
    moves = [
        move(JAN, "own", 1_000_00),
        move(JAN, "balance", 1_000_00),
        move(until, "balance", round(full.value)),
    ]
    result = simulate(InvestmentKind.pension, None, moves, RATES, until)
    assert result.real_rate == pytest.approx(20_000, rel=0.03)
    ahead = simulate(InvestmentKind.pension, None, moves, RATES, date(2026, 3, 3))
    assert ahead.value > result.value
    # Dois saldos na mesma semana dizem pouco.
    few = [*moves[:2], move(date(2026, 1, 8), "balance", 1_010_00)]
    assert simulate(CDI, 10_000, few, RATES, until).real_rate is None


def test_weekly_updates_add_up_to_a_measure() -> None:
    moves = [move(JAN, "own", 1_000_00)]
    for week in range(1, 6):
        moves.append(move(JAN + timedelta(weeks=week), "balance", 1_000_00 + week * 3_00))
    assert simulate(CDI, 10_000, moves, RATES, date(2026, 2, 9)).real_rate is not None


def test_income_tax_falls_with_time_and_ignores_losses() -> None:
    assert [round(income_tax(100, d), 1) for d in (180, 181, 361, 721)] == [22.5, 20, 17.5, 15]
    assert income_tax(-10, 1) == 0


def test_a_withdrawal_takes_the_oldest_money_first() -> None:
    moves = [
        move(JAN, "own", 100_00),
        move(date(2026, 2, 2), "own", 100_00),
        move(date(2026, 2, 3), "withdraw", 100_00),
    ]
    lots = simulate(InvestmentKind.other, None, moves, Cdi({}), date(2026, 2, 3)).lots
    assert [(lot.day, round(lot.cost)) for lot in lots] == [(date(2026, 2, 2), 100_00)]


def test_automatic_deposits_keep_the_past_when_the_amount_changes() -> None:
    plans = [
        Plan(from_date=date(2026, 1, 20), own_cents=100, company_cents=50, day=31),
        Plan(from_date=date(2026, 3, 1), own_cents=200, company_cents=0, day=5),
    ]
    found = [(m.date.isoformat(), m.kind.value, m.amount_cents) for m in automatic(plans, JAN)]
    assert found == []
    found = [
        (m.date.isoformat(), m.kind.value, m.amount_cents)
        for m in automatic(plans, date(2026, 3, 10))
    ]
    assert found == [
        ("2026-01-31", "own", 100),
        ("2026-01-31", "company", 50),
        ("2026-02-28", "own", 100),
        ("2026-02-28", "company", 50),
        ("2026-03-05", "own", 200),
    ]


def test_projection_with_and_without_growth() -> None:
    one = project([(1_000_00, 0.10, 0), (0, 0.0, 100_00)])[0]
    assert (one.years, one.total_cents, one.put_cents) == (1, 1_100_00 + 1_200_00, 2_200_00)


# --- As ações ---


def test_new_investment_estimates_from_the_next_day(dispatch: Dispatch) -> None:
    ok(dispatch, "definir_cdi", rate="13,65%")
    new = ok(dispatch, "novo", name="CDB Azul", rate="110% do CDI", balance=1000, invested=900)
    assert new.message == "CDB Azul: R$ 1.000,00, 110% do CDI."
    item = new.data.investments[0]
    assert (item.value_cents, item.earned_cents, item.estimated) == (1_000_00, 100_00, False)
    assert item.rate == 11_000
    # Mandar os mesmos argumentos já validados não muda a taxa (a API valida duas vezes).
    month = ok(dispatch, "resumo", now=later(30)).data.investments[0]
    assert month.estimated and 1_010_00 < month.value_cents < 1_013_00
    assert month.net_cents is not None and month.net_cents < month.value_cents


def test_real_numbers_as_a_balance_or_as_earnings(dispatch: Dispatch) -> None:
    ok(dispatch, "definir_cdi", rate=13.65)
    ok(dispatch, "novo", name="CDB Azul", rate=100, balance=1000)
    ok(dispatch, "movimentar", investment="cdb", amount=200, now=later(5))
    told = ok(dispatch, "atualizar", investment="azul", earned="9,50", now=later(30))
    assert "CDB Azul: R$ 1.209,50 em 17/12. Rendeu R$ 9,50 desde 17/11" in told.message
    assert "a estimativa era R$ 1" in told.message
    again = ok(dispatch, "atualizar", investment="azul", balance=1205, now=later(30))
    assert again.data.investments[0].earned_cents == 5_00  # corrigir no mesmo dia troca o saldo
    fall = ok(dispatch, "atualizar", investment="azul", balance=1200, now=later(40))
    assert "Caiu R$ 5,00" in fall.message


def test_cannot_take_more_than_there_is(dispatch: Dispatch) -> None:
    ok(dispatch, "novo", name="Caixinha", rate=100, balance=100)
    refused = dispatch("investimentos", "movimentar", investment="1", amount=150, kind="withdraw")
    assert not refused.ok and "menos que R$ 150,00" in refused.message
    ok(dispatch, "movimentar", investment="1", amount=100, kind="withdraw")
    assert ok(dispatch, "resumo").data.total_cents == 0


def test_pension_with_the_company_part(dispatch: Dispatch) -> None:
    ok(dispatch, "definir_cdi", rate=13.65)
    new = ok(dispatch, "novo", name="Previdência", kind="pension", balance=5000).data
    pension = new.investments[0].id
    ok(dispatch, "aporte_automatico", id=pension, own=300, company="300,00", day=20)
    data = ok(dispatch, "resumo", now=later(35)).data  # 20/11 e 20/12 já passaram
    item = data.investments[0]
    assert (item.own_cents, item.company_cents) == (5_600_00, 600_00)
    assert item.value_cents == 6_200_00 and not item.has_estimate
    assert (data.pension_cents, data.monthly_company_cents) == (6_200_00, 300_00)
    assert data.projections[0].put_cents == 6_200_00 + 12 * 600_00
    # Zerar para de somar, e o que já entrou fica.
    ok(dispatch, "aporte_automatico", id=pension, own=0, day=20, now=later(35))
    assert ok(dispatch, "resumo", now=later(90)).data.total_cents == 6_200_00


@pytest.mark.parametrize(
    ("action", "args", "message"),
    [
        ("novo", {"name": "X", "balance": 1}, "Falta a taxa"),
        ("novo", {"name": "X", "balance": 1, "rate": "muito"}, "Taxa inválida"),
        ("novo", {"name": "cdb azul", "balance": 1, "rate": 100}, "Já existe"),
        ("movimentar", {"investment": "poupança", "amount": 1}, "não achado"),
        ("movimentar", {"investment": "cd", "amount": 1}, "Mais de um"),
        ("movimentar", {"investment": "1", "amount": 1, "date": "2027-01-01"}, "não chegou"),
        ("movimentar", {"investment": "1", "amount": 1, "kind": "balance"}, "use atualizar"),
        ("atualizar", {"investment": "1"}, "um dos dois"),
        ("remover_movimento", {"id": 999}, "não encontrado"),
    ],
)
def test_refuses_with_a_reason(
    dispatch: Dispatch, action: str, args: dict[str, Any], message: str
) -> None:
    ok(dispatch, "novo", name="CDB Azul", rate=100, balance=100)
    ok(dispatch, "novo", name="CDB Verde", rate=100, balance=100)
    response = dispatch("investimentos", action, **args)
    assert not response.ok and message in response.message


def test_edit_and_remove(dispatch: Dispatch) -> None:
    ok(dispatch, "novo", name="LCI", rate=90, balance=100)
    edited = ok(dispatch, "editar", id=1, name="LCI Sol", rate=95, taxed=False).data
    assert (edited.investments[0].name, edited.investments[0].net_cents) == ("LCI Sol", None)
    balance = next(m for m in edited.investments[0].moves if m.kind == "balance")
    ok(dispatch, "remover_movimento", id=balance.id)
    assert ok(dispatch, "remover", id=1).data.investments == []


def test_investing_is_not_spending(dispatch: Dispatch) -> None:
    ok(dispatch, "novo", name="CDB", rate=100, balance=100)
    ok(dispatch, "movimentar", investment="cdb", amount=50)
    assert ok(dispatch, "listar", "financas").data == []


# --- A busca do CDI ---


class Bank:
    def __init__(self) -> None:
        self.asked: list[tuple[date, date]] = []
        self.inflation_asked = 0
        self.fails = False

    def inflation(self) -> tuple[date, int] | None:
        self.inflation_asked += 1
        if self.fails:
            raise JarvisError("Sem resposta do Banco Central.")
        return date(2026, 10, 1), 463

    def __call__(self, start: date, end: date) -> dict[date, int]:
        self.asked.append((start, end))
        if self.fails:
            raise JarvisError("Sem resposta do Banco Central.")
        days = [start + timedelta(days=i) for i in range((end - start).days)]
        return {d: 1365 for d in days if is_business_day(d)}


@pytest.fixture
def bank(db: Database) -> Iterator[tuple[Bank, InvestmentsModule]]:
    bank = Bank()
    module = InvestmentsModule(bank, bank.inflation)
    module.init(db)
    yield bank, module


def test_asks_the_bank_only_for_what_is_missing(
    bank: tuple[Bank, InvestmentsModule], db: Database, settings: Any
) -> None:
    server, module = bank

    def sync(now: datetime) -> None:
        module.sync(Context.create(db, settings.zone, now))

    sync(FIXED_NOW)
    assert server.asked == []  # sem investimento, nenhum pedido
    db.execute(
        "INSERT INTO investments (name, kind, rate, created_at) VALUES ('X', 'cdi', 10000, '')"
    )
    db.execute(
        "INSERT INTO investment_moves (investment_id, date, kind, amount_cents)"
        " VALUES (1, '2026-10-05', 'own', 100)"
    )
    server.fails = True
    sync(FIXED_NOW)
    sync(FIXED_NOW + timedelta(minutes=5))
    assert len(server.asked) == 1  # sem resposta: espera uma hora
    server.fails = False
    sync(FIXED_NOW + timedelta(hours=2))
    sync(FIXED_NOW + timedelta(hours=5))
    assert server.asked[1:] == [(date(2026, 10, 5), date(2026, 11, 17))]
    sync(FIXED_NOW + timedelta(days=1))
    assert server.asked[-1] == (date(2026, 11, 17), date(2026, 11, 18))
    # A inflação é mensal: falhou, tentou no dia seguinte, e só pede outra quando ela envelhece.
    assert server.inflation_asked == 2
    sync(FIXED_NOW + timedelta(days=20))
    assert server.inflation_asked == 2
    sync(FIXED_NOW + timedelta(days=40))
    assert server.inflation_asked == 3


# --- Os juros ---


def juros(dispatch: Dispatch) -> tuple[YieldReport, str]:
    response = ok(dispatch, "juros")
    return response.data, response.message


def test_yields_beside_the_cdi_and_the_inflation(dispatch: Dispatch, db: Database) -> None:
    ok(dispatch, "definir_cdi", rate="13,65")
    InvestmentRepository(db).put_inflation(date(2026, 10, 1), 482)
    ok(dispatch, "novo", name="CDB", kind="fixed", rate=12, balance=2000)
    ok(dispatch, "novo", name="LCI", kind="fixed", rate=12, balance=2000, taxed=False)
    ok(dispatch, "novo", name="Previdência", kind="pension", rate=100, balance=1000)
    ok(dispatch, "novo", name="Fundo", kind="other", balance=1000)
    data, text = juros(dispatch)
    cdb, lci, pension, fund = data.items
    # 12% ao ano são 0,9489% ao mês; com 15% de imposto, 10,2%; (1,102 / 1,0482) - 1 = 5,13%.
    assert (cdb.yearly, cdb.month_cents, cdb.yearly_net, cdb.above_inflation) == (
        1200, 18_98, 1020, 513,
    )  # fmt: skip
    # Um CDB de 100% do CDI fica com 11,6025%: o de 12% rende R$ 28,05 a menos por ano.
    assert cdb.year_gap_cents == -28_05
    # A isenta com a mesma taxa ganha dele: (12% - 11,6025%) de R$ 2.000.
    assert (lci.yearly_net, lci.year_gap_cents) == (1200, 7_95)
    # O imposto da previdência depende do plano: nada é suposto.
    assert (pension.yearly, pension.yearly_net, pension.year_gap_cents) == (1365, None, 0)
    assert (fund.yearly, fund.month_cents) == (None, None)
    assert data.month_cents == 18_98 * 2 + (pension.month_cents or 0)
    summary = ok(dispatch, "resumo").message
    assert summary.count("rende 12% ao ano hoje") == 2 and "rende 13,65% ao ano hoje" in summary
    assert "R$ 28,05 a menos por ano que 100% do CDI" in text and "Fundo: falta a taxa" in text


def test_yields_month_by_month(db: Database, settings: Settings) -> None:
    module = InvestmentsModule()
    module.init(db)

    def at(days: int) -> Context:
        return Context.create(db, settings.zone, later(days))

    assert module.juros(at(0), NoArgs()).data == YieldReport(
        items=[], month_cents=0, months=[], cdi=None, inflation=None, inflation_month=None
    )
    # Já valia mais do que foi posto: esse ganho é de antes, e não de novembro.
    new = NewInvestmentArgs.model_validate(
        {"name": "CDB", "kind": "other", "balance": 1100, "invested": 1000}
    )
    module.novo(at(0), new)
    update = InvestmentUpdateArgs.model_validate({"investment": "CDB", "balance": 1130})
    module.atualizar(at(20), update)
    data = module.juros(at(20), NoArgs()).data
    assert data is not None
    assert [(m.month, m.earned_cents) for m in data.months] == [("2026-11", 0), ("2026-12", 30_00)]
    later_on = module.juros(at(300), NoArgs()).data
    assert later_on is not None and len(later_on.months) == 6


def test_percent_text() -> None:
    assert [percent(r) for r in (11_000, 1365, 10_050)] == ["110%", "13,65%", "100,5%"]


def test_the_ai_only_writes_numbers_the_person_said() -> None:
    def doubt(args: Any, text: str) -> str | None:
        return doubt_about(args, [text], FIXED_NOW)

    move = InvestmentMoveArgs.model_validate({"investment": "cdb", "amount": 200})
    assert doubt(move, "coloquei 200 no cdb") is None
    assert doubt(move, "coloquei um dinheiro no cdb")
    earned = InvestmentUpdateArgs.model_validate({"investment": "cdb", "earned": "8,75"})
    assert doubt(earned, "meu cdb rendeu 8,75") is None
    assert doubt(earned, "meu cdb rendeu bem")
    new = NewInvestmentArgs.model_validate({"name": "CDB", "rate": 110, "balance": 500})
    assert doubt(new, "abri um cdb com 500 a 110% do cdi") is None
    assert doubt(new, "abri um cdb com 500")  # a taxa foi inventada


def test_correcting_the_last_move(dispatch: Dispatch) -> None:
    ok(dispatch, "novo", name="CDB Azul", rate=100, balance=1000)
    ok(dispatch, "movimentar", investment="azul", amount=500, now=later(1))
    fixed = ok(dispatch, "corrigir_movimento", investment="azul", amount=300, now=later(2))
    assert fixed.message == "Aporte de R$ 300,00 em CDB Azul, 18/11."
    moves = [m.amount_cents for m in fixed.data.investments[0].moves if m.kind is MoveKind.own]
    assert 300_00 in moves and 500_00 not in moves
    ok(dispatch, "movimentar", investment="azul", amount=100, kind="withdraw", now=later(3))
    much = dispatch(
        "investimentos", "corrigir_movimento", investment="azul", amount=9000, now=later(3)
    )
    assert not much.ok and "menos que" in much.message
    assert dispatch("investimentos", "remover_movimento", id=99).ok is False


def test_the_card_keeps_the_move_it_showed(
    dispatch: Dispatch, db: Database, settings: Settings, registry: ModuleRegistry
) -> None:
    ok(dispatch, "novo", name="CDB Azul", rate=100, balance=1000)
    ok(dispatch, "movimentar", investment="azul", amount=500)
    ctx = Context.create(db, settings.zone, FIXED_NOW)
    module = registry.get("investimentos")
    assert module
    args = CorrectMoveArgs(investment="azul", amount=Decimal(300))
    assert module.describe_target(ctx, args) == "CDB Azul: Aporte de R$ 500,00 em 17/11"
    sent = module.pin(ctx, args, {"investment": "azul", "amount": "300"})
    ok(dispatch, "movimentar", investment="azul", amount=50)
    moves = ok(dispatch, "corrigir_movimento", **sent).data.investments[0].moves
    own = sorted(m.amount_cents for m in moves if m.kind is MoveKind.own)
    assert {50_00, 300_00} <= set(own) and 500_00 not in own
