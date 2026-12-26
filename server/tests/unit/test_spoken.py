"""Valores como a voz entrega: por extenso ou sem a vírgula."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from jarvis.assistant.guards import amounts_in, mistake_in, quantities_in
from jarvis.core.clock import spans_in
from jarvis.core.dates import date_notes
from jarvis.core.spoken import cents_said
from jarvis.modules.routine.models import ChooseModeArgs


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("gastei trinta e dois e cinquenta no almoço", "32.50"),
        ("cinco e noventa de café", "5.90"),
        ("paguei cento e vinte de luz", "120"),
        ("trezentos e quarenta e cinco reais", "345"),
        ("mil e duzentos no aluguel", "1200"),
        ("dois mil e quinhentos", "2500"),
        ("trinta e dois mil", "32000"),
        ("vinte reais e quinze centavos", "20.15"),
        ("trinta e dois e meio", "32.5"),
        ("um real de bala", "1"),
        ("o mercado deu 212 e 40", "212.40"),
        ("comprei 2 livros de 40 cada", "80"),
        ("três cervejas de 12,50 cada", "37.50"),
        ("gastei 32,50", "32.50"),
    ],
)
def test_a_value_said_out_loud(text: str, value: str) -> None:
    assert Decimal(value) in amounts_in(text)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("gastei com um almoço", "1"),
        ("gastei 30 no almoço e 12 no café", "30.12"),
        ("paguei vinte e cinco", "20.05"),
        ("comprei 2 livros de 40", "80"),
    ],
)
def test_nothing_is_invented(text: str, value: str) -> None:
    assert Decimal(value) not in amounts_in(text)


def test_the_cents_need_a_money_verb() -> None:
    assert cents_said("o mercado deu 212 e 40") == ("212 e 40", Decimal("212.40"))
    assert cents_said("li as páginas 12 e 40") is None
    assert cents_said("paguei 20 e 30 cada") is None


@pytest.mark.parametrize(
    ("text", "clocks", "minutes"),
    [
        ("aula das 19 às 22", {"19:00", "22:00"}, 180),
        ("estudei das 14h às 16h30", {"14:00", "16:30"}, 150),
        ("das 7 às 9 da noite", {"07:00", "09:00", "19:00", "21:00"}, 120),
        ("trabalhei das 11 às 2", {"11:00", "14:00"}, 180),
        ("de 8:30 até 10:00", {"08:30", "10:00", "20:30", "22:00"}, 90),
    ],
)
def test_a_span_of_time(text: str, clocks: set[str], minutes: int) -> None:
    [span] = spans_in(text)
    assert (set(span.options), span.minutes) == (clocks, minutes)
    assert minutes in quantities_in(text)


def test_what_is_not_a_span_of_time() -> None:
    for text in ("li da 10 a 30", "as duas às 3", "de 20/12 a 25/12", "da 22 às 25"):
        assert list(spans_in(text)) == [], text


def test_next_week_goes_from_monday_to_sunday() -> None:
    friday = datetime(2026, 12, 25, 19, tzinfo=UTC)
    assert "2026-12-28 a 2027-01-03" in date_notes("semana que vem tô de férias", friday)
    assert "2027-01-01 a 2027-01-31" in date_notes("viajo no mês que vem", friday)


@pytest.mark.parametrize(
    ("said", "wrong"),
    [
        ("semana que vem tô de férias", True),
        ("amanhã viajo", True),
        ("hoje e amanhã viajo", False),
        ("hoje tá um caos", False),
        ("tô viajando", False),
    ],
)
def test_the_mode_of_another_day_needs_the_day(said: str, wrong: bool) -> None:
    friday = datetime(2026, 12, 25, 19, tzinfo=UTC)
    assert (mistake_in(ChooseModeArgs(mode="Viagem"), friday, said) is not None) is wrong
