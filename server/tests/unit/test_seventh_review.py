"""Achados da sétima revisão independente."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from jarvis.assistant.guards import (
    amounts_in,
    doubt_about,
    forgotten_time,
    meant_to_correct,
    meant_to_move,
    mistake_in,
    without_claims,
    without_insides,
)
from jarvis.modules.finance.models import AddTransactionArgs, TransactionIdArgs
from jarvis.modules.investments.models import InvestmentMoveArgs
from jarvis.modules.planning.models import PayBillArgs
from jarvis.modules.routine.models import CheckinArgs, NewHabitArgs, RemindArgs
from jarvis.modules.tasks.models import AddTaskArgs, TaskIdArgs

FRIDAY = datetime(2026, 12, 25, 9, tzinfo=ZoneInfo("America/Sao_Paulo"))


@pytest.mark.parametrize(
    "said",
    [
        "me lembra dos suplementos as 8 todo dia",
        "todo dia 8 horas me lembra dos suplementos",
        "me lembra de ler às oito da noite",
        "às sete e meia da manhã",
        "muda o lembrete dos suplementos pras 9",
        "quinze pras sete",
        "meio-dia",
    ],
)
def test_a_time_said_in_any_way_reaches_the_card(said: str) -> None:
    assert mistake_in(RemindArgs(habit="Suplementos", time="08:00"), FRIDAY, said) is None


def test_taking_out_the_trash_does_not_turn_a_reminder_off() -> None:
    said = "me lembra de tirar o lixo e dos suplementos"
    assert mistake_in(RemindArgs(habit="Suplementos"), FRIDAY, said)
    assert mistake_in(RemindArgs(habit="Leitura"), FRIDAY, "tira o aviso de leitura") is None


@pytest.mark.parametrize(
    ("action", "task", "said", "blocked"),
    [
        ("feito", 1, "comprei o pão, adia o dentista pra sexta", False),
        ("remover", 1, "cancela o pão e passa o dentista pra sexta", False),
        ("feito", 2, "liguei pro dentista, ele mudou o horario", False),
        ("feito", 2, "muda o dentista pra amanhã", True),
        ("feito", 2, "o dentista mudou pra terça às 14h", True),
    ],
)
def test_two_requests_in_one_phrase(action: str, task: int, said: str, blocked: bool) -> None:
    tasks = [(1, "Comprar pão"), (2, "Ligar para o dentista")]
    assert (meant_to_move(action, TaskIdArgs(id=task), said, tasks) is not None) is blocked


@pytest.mark.parametrize(
    ("bill", "said", "sure"),
    [
        ("Luz", "paguei a conta de água", False),
        ("Academia", "treinei na academia", False),
        ("Internet", "chegou a conta da internet", False),
        ("Internet", "a internet caiu", False),
        ("Internet", "paguei a internet", True),
        ("Internet", "internet paga", True),
        ("Salário", "o salário caiu", True),
        ("Luz", "fiz o pix da luz", True),
    ],
)
def test_a_bill_needs_to_be_cited_and_paid(bill: str, said: str, sure: bool) -> None:
    assert (doubt_about(PayBillArgs(bill=bill), [said], FRIDAY) is None) is sure


def test_a_repeated_checkin_asks_first() -> None:
    before = "estudei 40 minutos"
    again = CheckinArgs(habit="Estudo", amount=40)
    assert doubt_about(again, ["li 10 páginas", before], FRIDAY)
    more = CheckinArgs(habit="Estudo", amount=30)
    assert doubt_about(more, ["mais 30 min", before], FRIDAY) is None
    spoken = CheckinArgs(habit="Estudo", amount=45)
    assert doubt_about(spoken, ["estudei quarenta e cinco minutos"], FRIDAY) is None


@pytest.mark.parametrize(
    ("action", "said", "blocked"),
    [
        ("add", "fui no mercado de novo e gastei 35, na verdade nem precisava", False),
        ("remover", "me enganei, não teve almoço hoje, cancela", False),
        ("remover", "na verdade cancela o almoço", False),
        ("remover", "errei esse gasto não existe", False),
        ("remover", "na verdade foi 35", True),
        ("add", "na verdade foi 35", True),
    ],
)
def test_correcting_is_not_a_new_item(action: str, said: str, blocked: bool) -> None:
    new = AddTransactionArgs(description="Almoço", amount=Decimal(35))
    args = new if action == "add" else TransactionIdArgs(id=1)
    assert (meant_to_correct(action, args, said, [(1, "Almoço")]) is not None) is blocked


@pytest.mark.parametrize(
    ("description", "said", "invoice"),
    [
        ("Fatura de luz", "paguei a fatura de luz 120", False),
        ("Fatura da internet", "paguei a fatura da internet 90", False),
        ("Juros da fatura", "paguei 40 de juros da fatura", False),
        ("Mercado no cartão", "50 no mercado no cartao, vai cair na proxima fatura", False),
        ("Cartão de crédito", "paguei o cartão de crédito 1200", True),
        ("Nubank", "paguei a fatura do nubank 1200", True),
        ("Fatura do mês", "a fatura veio 1890", True),
    ],
)
def test_which_invoice(description: str, said: str, invoice: bool) -> None:
    args = AddTransactionArgs(description=description, amount=Decimal(50))
    assert (mistake_in(args, FRIDAY, said) is not None) is invoice


def test_a_useful_answer_is_kept() -> None:
    for reply in ("Você tem a tarefa Comprar ferramentas.", "Foram R$ 80 na Casa das Ferramentas."):
        assert without_insides(reply) == reply
    spent = "Este mês você gastou R$ 40,00 no total, em 1 gasto registrado."
    assert without_claims(spent) == spent
    today = "Pronto, hoje você tem dentista às 15h."
    assert without_claims(today) == "Hoje você tem dentista às 15h."
    assert without_claims("Meditação adicionada à sua rotina.") == ""


@pytest.mark.parametrize(
    "said", ["o almoço foi 35 e 10 de sobremesa", "gastei 50 e 30 reais", "paguei 40 e 15 de frete"]
)
def test_the_second_value_has_its_own_name(said: str) -> None:
    assert all(n == n.to_integral_value() for n in amounts_in(said))


@pytest.mark.parametrize(
    ("said", "time"),
    [
        ("amanhã tenho médico às 10h, me lembra umas 2 horas antes", "08:00"),
        ("amanhã tenho médico às 10h, me avisa doze minutos antes", "09:48"),
    ],
)
def test_more_ways_to_say_before(said: str, time: str) -> None:
    args = AddTaskArgs(title="Médico", due_date=date(2026, 12, 26))
    assert forgotten_time(args, said, FRIDAY) == time


def test_an_archived_habit_comes_back_with_its_history(dispatch: Any) -> None:
    made = dispatch("rotina", "novo_habito", name="Meditação", amount=10)
    assert made.ok, made.message
    habit = next(h for h in made.data.habits if h.name == "Meditação")
    assert dispatch("rotina", "arquivar_habito", id=habit.id).ok
    back = dispatch("rotina", "novo_habito", name="meditacao", amount=10)
    assert [h.id for h in back.data.habits if h.name == "Meditacao"] == [habit.id]


def test_an_investment_is_corrected_and_not_added_again() -> None:
    args = InvestmentMoveArgs(investment="CDB", amount=Decimal(300))
    before = ["coloquei mais 500 no cdb"]
    assert "corrigir_movimento" in (mistake_in(args, FRIDAY, "na verdade foi 300", before) or "")
    assert mistake_in(args, FRIDAY, "coloquei 300 no cdb", before) is None
    assert mistake_in(args, FRIDAY, "na verdade coloquei 300 no cdb") is None
    income = AddTransactionArgs(description="CDB Azul", amount=Decimal(300))
    assert meant_to_correct("add", income, "na verdade foi 300", [(3, "Cinema")])
    bought = "na verdade gastei 300 no cinema"
    assert meant_to_correct("add", income, bought, [(3, "Mercado")]) is None


@pytest.mark.parametrize(
    ("said", "chore"),
    [
        ("preciso trocar a lente de contato a cada 15 dias", True),
        ("me lembra de regar as plantas todo dia", True),
        ("quero começar a correr 2x por semana", False),
        ("preciso começar a meditar todo dia", False),
        ("cria o hábito de alongar", False),
    ],
)
def test_a_chore_is_not_a_habit(said: str, chore: bool) -> None:
    assert (mistake_in(NewHabitArgs(name="Algo"), FRIDAY, said) is not None) is chore
