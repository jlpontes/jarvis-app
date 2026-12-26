"""Tarefas que voltam e a frase que vira tarefa. FIXED_NOW é terça-feira, 17/11/2026, 12:00."""

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from jarvis.modules.tasks.phrase import understand
from jarvis.modules.tasks.repeat import parse_repeat
from tests.conftest import FIXED_NOW, Dispatch

TODAY = date(2026, 11, 17)
NOW = datetime(2026, 11, 17, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))


def ok(dispatch: Dispatch, action: str, **args: Any) -> Any:
    response = dispatch("tarefas", action, **args)
    assert response.ok, response.message
    return response


def pending(dispatch: Dispatch) -> list[tuple[str, str]]:
    return [(t.title, str(t.due_date)) for t in ok(dispatch, "listar").data]


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("toda segunda", "toda segunda"),
        ("todas as terças e quintas", "toda terça e quinta"),
        ("toda segunda, quarta e sexta-feira", "toda segunda, quarta e sexta"),
        ("aos sábados", "todo sábado"),
        ("todo dia", "todo dia"),
        ("todos os dias", "todo dia"),
        ("diariamente", "todo dia"),
        ("todo dia útil", "todo dia útil"),
        ("dias úteis", "todo dia útil"),
        ("todo dia 5", "todo dia 5"),
        ("todo mês no dia 31", "todo dia 31"),
        ("toda semana", "toda terça"),
        ("todo mês", "todo dia 17"),
        ("a cada 10 dias", "a cada 10 dias"),
        ("a cada duas semanas", "a cada 14 dias"),
    ],
)
def test_repeat_reads_and_writes_the_same(text: str, label: str) -> None:
    repeat = parse_repeat(text, TODAY)
    assert repeat.label == label
    assert parse_repeat(label, date(2020, 1, 1)) == repeat


@pytest.mark.parametrize("text", ["às vezes", "toda hora", "todo dia 40", "toda segunda cedo"])
def test_unknown_repeat_is_refused(dispatch: Dispatch, text: str) -> None:
    assert not dispatch("tarefas", "add", title="x", repeat=text).ok


def test_next_day() -> None:
    monday = parse_repeat("toda segunda", TODAY)
    assert monday.first(TODAY) == date(2026, 11, 23)
    # Feita antes da hora: vale a semana seguinte. Atrasada: as que passaram não se acumulam.
    assert monday.next(date(2026, 11, 23), date(2026, 11, 20)) == date(2026, 11, 30)
    assert monday.next(date(2026, 11, 2), TODAY) == date(2026, 11, 23)
    last = parse_repeat("todo dia 31", TODAY)
    assert last.first(TODAY) == date(2026, 11, 30)
    assert last.next(date(2026, 11, 30), date(2026, 11, 30)) == date(2026, 12, 31)
    assert parse_repeat("a cada 10 dias", TODAY).next(date(2026, 11, 1), TODAY) == date(
        2026, 11, 27
    )


@pytest.mark.parametrize(
    ("text", "title", "day", "time", "repeat"),
    [
        ("pagar o boleto sexta às 10h", "Pagar o boleto", "2026-11-20", "10:00", None),
        ("me lembra de ligar pra Ana amanhã", "Ligar pra Ana", "2026-11-18", None, None),
        ("levar o lixo toda segunda às 20h", "Levar o lixo", None, "20:00", "toda segunda"),
        ("trocar a lente a cada 15 dias", "Trocar a lente", None, None, "a cada 15 dias"),
        ("entregar o trabalho até dia 5 de março", "Entregar o trabalho", "2027-03-05", None, None),
        ("tirar o bolo daqui a 20 minutos", "Tirar o bolo", "2026-11-17", "12:20", None),
        ("reunião de sexta que vem, 15h", "Reunião", "2026-11-20", "15:00", None),
        ("amanhã às 9h dentista", "Dentista", "2026-11-18", "09:00", None),
        ("comprar pão", "comprar pão", None, None, None),
        ("comprar 3 pães", "comprar 3 pães", None, None, None),
        ("contar o que fiz ontem", "contar o que fiz ontem", None, None, None),
        ("amanhã", "amanhã", None, None, None),
    ],
)
def test_phrases(text: str, title: str, day: str, time: str | None, repeat: str | None) -> None:
    found = understand(text, NOW)
    due = found.due_date.isoformat() if found.due_date else None
    assert (found.title, due, found.due_time, found.repeat) == (title, day, time, repeat)


def test_understand_fills_the_day_without_saving(dispatch: Dispatch) -> None:
    found = ok(dispatch, "entender", text="levar o lixo toda segunda às 20h").data
    assert found.due_date == date(2026, 11, 23)
    # A hora de hoje já passou.
    assert ok(dispatch, "entender", text="ligar às 09:00").data.due_date == date(2026, 11, 18)
    assert ok(dispatch, "listar").data == []
    said = ok(dispatch, "anotar", text="levar o lixo toda segunda às 20h").message
    assert said == "Tarefa #1 adicionada: Levar o lixo (seg 23/11 às 20:00, toda segunda)"


def test_one_open_copy_at_a_time(dispatch: Dispatch) -> None:
    ok(dispatch, "add", title="Lixo", repeat="toda terça", due_time="20:00", priority="high")
    assert pending(dispatch) == [("Lixo", "2026-11-17")]
    assert ok(dispatch, "feito", id=1).message.endswith("A próxima é ter 24/11")
    following = ok(dispatch, "listar").data
    assert [(t.due_time, t.priority, t.repeat) for t in following] == [
        ("20:00", "high", "toda terça")
    ]
    ok(dispatch, "reabrir", id=1)  # "Desfazer" não deixa a próxima sobrando
    assert pending(dispatch) == [("Lixo", "2026-11-17")]


def test_reopening_an_old_one_does_not_start_a_second_chain(dispatch: Dispatch) -> None:
    ok(dispatch, "add", title="Lixo", repeat="toda terça")
    ok(dispatch, "feito", id=1)
    ok(dispatch, "feito", id=2, now=FIXED_NOW + timedelta(days=7))
    ok(dispatch, "reabrir", id=1)
    ok(dispatch, "feito", id=1)
    assert pending(dispatch) == [("Lixo", "2026-12-01")]


def test_edit_the_repeat(dispatch: Dispatch) -> None:
    ok(dispatch, "add", title="Lixo", due_date="2026-11-18")
    changed = ok(dispatch, "editar", id=1, repeat="toda segunda").data
    assert (changed.due_date, changed.repeat) == (date(2026, 11, 23), "toda segunda")
    moved = ok(dispatch, "editar", id=1, due_date="2026-11-24").data  # só desta vez
    assert (moved.due_date, moved.repeat) == (date(2026, 11, 24), "toda segunda")
    assert ok(dispatch, "editar", id=1, repeat=None).data.repeat is None
    ok(dispatch, "editar", id=1, repeat="todo dia")
    gone = ok(dispatch, "editar", id=1, due_date=None).data
    assert (gone.due_date, gone.repeat) == (None, None)
