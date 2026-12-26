"""Achados da sexta revisão independente: frases do dia a dia que as regras liam errado."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pydantic import BaseModel

from jarvis.assistant.guards import (
    amounts_in,
    doubt_about,
    false_claim,
    forgotten_time,
    meant_to_correct,
    mistake_in,
    unrelated,
    unrelated_money,
    without_insides,
)
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.dates import weekdays_in
from jarvis.modules.agenda.models import AbsenceArgs
from jarvis.modules.finance.models import AddTransactionArgs
from jarvis.modules.planning.models import NewBillArgs, PayBillArgs
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.routine.models import CheckinArgs, ChooseModeArgs, RemindArgs
from jarvis.modules.tasks.models import AddTaskArgs

FRIDAY = datetime(2026, 12, 25, 9, tzinfo=ZoneInfo("America/Sao_Paulo"))
TOMORROW = date(2026, 12, 26)


def bill(day: int) -> NewBillArgs:
    return NewBillArgs.model_validate({"name": "Academia", "amount": 110, "day": day})


@pytest.mark.parametrize(
    ("said", "cents"),
    [
        ("paguei 40 e 15 de gorjeta", False),
        ("gastei 30 e 20 no mercado e na padaria", False),
        ("o mercado deu 212 e 40", True),
        ("gastei 32 e 50 no almoço", True),
    ],
)
def test_two_values_are_not_one_with_cents(said: str, cents: bool) -> None:
    assert any(n != n.to_integral() for n in amounts_in(said)) is cents


@pytest.mark.parametrize(
    ("said", "time"),
    [
        ("amanhã tenho médico às 10h, me lembra 1 hora e 30 minutos antes", "08:30"),
        ("amanhã tenho médico às 10h, me lembra 1h30 antes", "08:30"),
        ("amanhã tenho médico às 10h, me avisa quarenta e cinco minutos antes", "09:15"),
        ("amanhã tenho médico às 10h, me lembra 2h antes", "08:00"),
        ("amanhã tenho médico às 10h, me avisa com 20 minutos de antecedência", "09:40"),
        ("amanhã tenho médico às 10h, me lembra um dia antes", None),
        ("amanhã, voo às 1h da madrugada, me lembra 3 horas antes", None),
        ("amanhã me lembra às 10h antes da aula", "10:00"),
    ],
)
def test_the_reminder_before(said: str, time: str | None) -> None:
    args = AddTaskArgs(title="Médico", due_date=TOMORROW)
    assert forgotten_time(args, said, FRIDAY) == time
    if time:
        timed = AddTaskArgs(title="Médico", due_date=TOMORROW, due_time=time)
        assert doubt_about(timed, [said], FRIDAY) is None


@pytest.mark.parametrize(
    ("args", "said", "wrong"),
    [
        (bill(5), "academia 110, dia 05", False),
        (bill(26), "academia 110, vence amanhã", False),
        (bill(25), "academia 110, vence hoje", False),
        (bill(30), "academia 110, no fim do mês", False),
        (bill(5), "academia 110, quinto dia útil", False),
        (bill(20), "academia 110, dia primeiro", True),
        (bill(10), "academia 110, no fim do mês", True),
        (ChooseModeArgs(mode="Viagem"), "até sexta tô de férias", False),
        (ChooseModeArgs(mode="Viagem"), "a partir de agora, até dia 5, férias", False),
        (ChooseModeArgs(mode="Leve"), "ontem trabalhei demais, me deixa no leve", False),
        (ChooseModeArgs(mode="Viagem"), "sexta viajo", True),
        (AbsenceArgs(title="Inglês"), "faltei no inglês, amanhã eu reponho", False),
        (RemindArgs(habit="Leitura"), "não me deixa esquecer de ler", True),
        (RemindArgs(habit="Leitura"), "não quero esquecer de ler", True),
        (RemindArgs(habit="Leitura"), "desativa o lembrete de leitura", False),
        (RemindArgs(habit="Leitura"), "não quero mais aviso de leitura", False),
        (RemindArgs(habit="Leitura"), "deixa a leitura sem lembrete", False),
        (RemindArgs(habit="Leitura"), "me avisa para ler", True),
        (RemindArgs(habit="Leitura", time="09:00"), "não me deixa esquecer de ler", True),
        (RemindArgs(habit="Leitura", time="21:00"), "me avisa para ler às 9 da noite", False),
        (CheckinArgs(habit="Academia"), "não treinei, acordei tarde", True),
        (PayBillArgs(bill="Internet"), "paguei a internet?", True),
    ],
)
def test_everyday_phrases(args: BaseModel, said: str, wrong: bool) -> None:
    assert (mistake_in(args, FRIDAY, said) is not None) is wrong


def test_what_is_not_clear_becomes_a_card() -> None:
    args = PayBillArgs(bill="Internet")
    unclear = "não consegui antes, mas paguei"
    assert mistake_in(args, FRIDAY, unclear) is None
    assert doubt_about(args, [unclear], FRIDAY) == "não ficou claro se isso já aconteceu"
    assert doubt_about(args, ["paguei a internet"], FRIDAY) is None


@pytest.mark.parametrize(
    ("said", "other"),
    [
        (["remarca o compromisso de amanhã pra depois"], False),
        (["não vou mais no compromisso de amanhã"], False),
        (["cancela o que eu tenho amanhã"], False),
        (["o que eu tenho amanhã"], True),
        (["cancela", "o que eu tenho amanhã?"], False),
        (["cancela o jantar", "o que eu tenho amanhã?"], True),
        (["já almocei", "cancela o compromisso de amanhã"], True),
    ],
)
def test_pointing_without_a_name(said: list[str], other: bool) -> None:
    assert unrelated("sábado 26/12 20:00 Cinema com a Bia", said) is other


def test_a_question_may_hear_that_it_was_canceled() -> None:
    reply = "Sim, o cinema foi cancelado."

    def claim(said: str) -> str | None:
        return false_claim(reply, changed=False, proposed=False, looked=True, said=said)

    assert claim("o cinema foi cancelado?") is None
    assert claim("cancela o cinema") and claim("pode cancelar o cinema?")


def spend(dispatch: Any, text: str, amount: int, **more: object) -> None:
    dispatch("financas", "add", description=text, amount=amount, **more)


def total(dispatch: Any, text: str, kind: str = "expense") -> int:
    return dispatch("financas", "buscar", text=text, kind=kind).data.total_cents


def test_a_search_is_for_what_was_asked(dispatch: Any) -> None:
    spend(dispatch, "Uber", 20)
    spend(dispatch, "Uberlândia Hotel", 300)
    spend(dispatch, "Supermercado Dia", 50)
    assert total(dispatch, "uber") == 2_000
    assert total(dispatch, "gastos com uber") == 2_000
    assert total(dispatch, "uberl") == 30_000  # sem nada exato, vale o começo
    assert total(dispatch, "dia") == 5_000
    assert total(dispatch, "de") == total(dispatch, "🍔") == 0
    for everything in ("todas as despesas", "gastos mensais", "tudo", "gastos por mês"):
        assert total(dispatch, everything) == 37_000, everything


def test_a_quoted_place_is_only_that_place(dispatch: Any) -> None:
    spend(dispatch, "Padaria", 10)
    spend(dispatch, "Padaria Central", 40)
    assert total(dispatch, "padaria") == 5_000
    assert total(dispatch, '"Padaria"') == 1_000
    for place in dispatch("financas", "buscar", text="padaria").data.places:
        assert total(dispatch, f'"{place.name}"') == place.total_cents


def test_income_saved_in_another_category_is_found(dispatch: Any) -> None:
    spend(dispatch, "Salário", 5000, kind="income", category="outros")
    assert total(dispatch, "salário", kind="income") == 500_000


def test_my_part_does_not_erase_the_company_part(dispatch: Any) -> None:
    dispatch("investimentos", "novo", name="Previdência", kind="pension", balance=1000)

    def monthly(**args: object) -> str:
        return dispatch("investimentos", "aporte_mensal", investment="Previdência", **args).message

    assert "300,00 da empresa" in monthly(own=300, company=300, day=5)
    assert "300,00 da empresa" in monthly(own=400, day=5)
    assert "da empresa" not in monthly(own=400, company=0, day=5)


def test_a_limit_uses_the_spelling_that_exists(
    dispatch: Any, db: Database, settings: Settings
) -> None:
    dispatch("planejamento", "definir_orcamento", category="saude", limit=200)
    assert PlanningRepository(db).budgets() == {"saúde": 20_000}


@pytest.mark.parametrize(
    ("said", "other"),
    [
        ("o almoço foi 35 e não 40", True),
        ("o presente foi 25 e não 30", True),  # 25 é o dia, e não o valor
        ("o cinema foi 70", False),
        ("apaga o de lazer", False),
        ("era 70 e não 80", False),
        ("apaga o último gasto", False),
        ("apaga o gasto de ontem", False),
        ("apaga o #3", False),
        ("o ingresso do show foi 70", False),
    ],
)
def test_the_money_item_was_cited(said: str, other: bool) -> None:
    assert unrelated_money("#3 25/12 -R$ 80,00 Cinema (lazer)", said) is other


@pytest.mark.parametrize(
    ("description", "said", "wrong"),
    [
        ("Fatura do cartão", "a fatura do cartão veio 1890", True),
        ("Cartão Azul", "paguei a fatura, 1890", True),
        ("Almoço", "paguei a fatura e gastei 30 no almoço", False),
        ("Cartão de aniversário", "gastei 12 num cartão de aniversário", False),
    ],
)
def test_the_invoice_total_is_not_a_new_expense(description: str, said: str, wrong: bool) -> None:
    args = AddTransactionArgs(description=description, amount=Decimal(30))
    assert (mistake_in(args, FRIDAY, said) is not None) is wrong


@pytest.mark.parametrize(
    ("said", "description", "correcting"),
    [
        ("na verdade foi 35", "almoço", True),
        ("o almoço foi 35 e não 40", "almoço", True),
        ("não, foi 35", "Almoço", True),
        ("me enganei, o almoço deu 35", "almoço", True),
        ("gastei 35 no almoço", "almoço", False),
        ("não foi caro, 35 no almoço", "almoço", False),
        ("na verdade gastei 20 no café também", "café", False),
    ],
)
def test_a_correction_edits(said: str, description: str, correcting: bool) -> None:
    args = AddTransactionArgs(description=description, amount=Decimal(35))
    found = meant_to_correct("add", args, said, [(12, "Almoço"), (3, "Cinema")])
    assert (found is not None and "#12" in found) is correcting


def test_the_reply_does_not_talk_about_its_insides() -> None:
    reply = "Entendido. Não chamei nenhuma ferramenta. Se quiser anotar algo, é só falar."
    assert without_insides(reply) == "Entendido. Se quiser anotar algo, é só falar."
    assert without_insides("Nenhuma ferramenta foi usada.") == "Certo."


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("aula segunda e quarta às 19h", {0, 2}),
        ("de segunda a sexta às 7h", {0, 1, 2, 3, 4}),
        ("sábado e domingo", {5, 6}),
        ("de sexta até domingo", {4, 5, 6}),
        ("amanhã às 10h", set[int]()),
    ],
)
def test_weekdays_cited(text: str, days: set[int]) -> None:
    assert weekdays_in(text) == days


@pytest.mark.parametrize(
    ("said", "day", "sure"),
    [
        ("sexta eu viajo", FRIDAY.date(), False),  # hoje é sexta: a pessoa fala da próxima
        ("sexta eu viajo", date(2027, 1, 1), True),
        ("segunda da outra semana eu viajo", date(2027, 1, 4), True),
        ("viajo semana que vem", date(2026, 12, 29), True),
        ("viajo dia 10", date(2027, 1, 11), False),
        ("dia 10 tem prova, me avisa 2 dias antes", date(2027, 1, 8), True),
        ("vou viajar", date(2027, 1, 8), True),
    ],
)
def test_the_day_is_the_one_cited(said: str, day: date, sure: bool) -> None:
    args = ChooseModeArgs(mode="Viagem", date=day)
    assert (doubt_about(args, [said], FRIDAY) is None) is sure
