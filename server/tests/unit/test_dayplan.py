"""O plano do dia e a próxima ficha. FIXED_NOW é terça-feira, 17/11/2026, 12:00."""

from datetime import timedelta
from typing import Any

import pytest

from jarvis.modules.training.module import next_name
from tests.conftest import FIXED_NOW, Dispatch

NORMAL = 1


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def plan(dispatch: Dispatch, **args: Any) -> list[tuple[str, str, str, bool]]:
    data = ok(dispatch, "plano", "dia", **args).data
    return [(s.start, s.end, s.title, s.proposed) for s in data.slots]


def routine(dispatch: Dispatch, *items: dict[str, Any]) -> None:
    ok(dispatch, "rotina", "salvar_modo", id=NORMAL, name="Normal", items=list(items))


def habit(dispatch: Dispatch, name: str, **more: Any) -> int:
    ok(dispatch, "rotina", "salvar_habito", name=name, unit="minutes", **more)
    return ok(dispatch, "rotina", "configuracao").data.habits[-1].id


def test_a_free_day(dispatch: Dispatch) -> None:
    said = ok(dispatch, "plano", "dia")
    assert said.data.slots == [] and "tempo é livre" in said.message


def test_fits_around_work_and_events(dispatch: Dispatch) -> None:
    study = habit(dispatch, "Estudo", north=True)
    work = {"title": "Trabalho", "start_time": "09:00", "end_time": "18:00"}
    routine(dispatch, work, {"title": "Dormir", "start_time": "22:30"},
            {"habit_id": study, "target": 60, "min_target": 20})  # fmt: skip
    ok(dispatch, "agenda", "criar", title="Cinema", date="2026-11-17", start_time="19:30",
       end_time="21:30")  # fmt: skip
    ok(dispatch, "tarefas", "add", title="Pagar boleto", due_date="2026-11-16")
    ok(dispatch, "tarefas", "add", title="Remédio", due_date="2026-11-17", priority="high")
    ok(dispatch, "tarefas", "add", title="Ligar", due_date="2026-11-17", due_time="21:30")
    ok(dispatch, "tarefas", "add", title="Só amanhã", due_date="2026-11-18")
    assert plan(dispatch) == [
        ("09:00", "18:00", "Trabalho", False),
        ("18:00", "18:30", "Remédio", True),
        ("18:40", "19:30", "Estudo", True),  # não cabe inteiro, mas passa do mínimo
        ("19:30", "21:30", "Cinema", False),
        ("21:30", "22:00", "Ligar", False),
        ("22:00", "22:30", "Pagar boleto", True),
        ("22:30", "23:00", "Dormir", False),
    ]
    assert [t.due_time for t in ok(dispatch, "tarefas", "listar").data].count(None) == 3


def test_what_does_not_fit_is_said(dispatch: Dispatch) -> None:
    routine(dispatch, {"title": "Mutirão", "start_time": "08:00", "end_time": "21:45"})
    ok(dispatch, "tarefas", "add", title="Pagar boleto", due_date="2026-11-17")
    data = ok(dispatch, "plano", "dia").data
    assert data.left == ["Pagar boleto"] and not any(s.proposed for s in data.slots)


def test_what_is_done_leaves_the_plan(dispatch: Dispatch) -> None:
    study = habit(dispatch, "Estudo")
    routine(dispatch, {"habit_id": study, "target": 60, "min_target": 20})
    ok(dispatch, "rotina", "registrar", habit="Estudo", amount=15)
    assert plan(dispatch) == [("12:00", "12:45", "Estudo", True)]
    ok(dispatch, "rotina", "registrar", habit="Estudo", amount=20)
    assert plan(dispatch) == []


def test_tomorrow_starts_in_the_morning(dispatch: Dispatch) -> None:
    ok(dispatch, "tarefas", "add", title="De hoje", due_date="2026-11-17")
    ok(dispatch, "tarefas", "add", title="De amanhã", due_date="2026-11-18")
    assert plan(dispatch, date="2026-11-18") == [("08:00", "08:30", "De amanhã", True)]
    assert not dispatch("plano", "dia", date="2026-11-16").ok


def test_a_list_is_not_a_plan(dispatch: Dispatch) -> None:
    for i in range(9):
        ok(dispatch, "tarefas", "add", title=f"t{i}", due_date="2026-11-17")
    data = ok(dispatch, "plano", "dia").data
    assert len(data.slots) == 6 and data.left == ["t6", "t7", "t8"]


def test_late_at_night(dispatch: Dispatch) -> None:
    ok(dispatch, "tarefas", "add", title="Pagar boleto", due_date="2026-11-17")
    late = FIXED_NOW + timedelta(hours=11, minutes=30)  # 23:30
    assert ok(dispatch, "plano", "dia", now=late).data.left == ["Pagar boleto"]


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        ("ABAB", "A"),
        ("ABCABC", "A"),
        ("CABCABCA", "B"),
        ("ABCAB", None),  # ainda não deu duas voltas
        ("AAAA", None),
        ("ABCACB", None),
        ("", None),
    ],
)
def test_next_workout(names: str, expected: str | None) -> None:
    assert next_name(list(names)) == expected


def test_timed_tasks_are_never_lost_or_repeated(dispatch: Dispatch) -> None:
    ok(dispatch, "tarefas", "add", title="Cedo", due_date="2026-11-17", due_time="09:00")
    ok(dispatch, "tarefas", "add", title="Amanhã", due_date="2026-11-18", due_time="10:00")
    assert plan(dispatch) == [("12:00", "12:30", "Cedo", True)]
    assert plan(dispatch, date="2026-11-18") == [("10:00", "10:30", "Amanhã", False)]


def test_bedtime_after_midnight_closes_the_day(dispatch: Dispatch) -> None:
    read = habit(dispatch, "Leitura")
    items = [
        {"title": "Dormir", "start_time": "00:30"},
        {"title": "Acordar", "start_time": "08:00"},
        {"title": "Trabalho", "start_time": "09:00", "end_time": "18:00"},
        {"habit_id": read, "target": 20},
    ]
    routine(dispatch, *items)
    slots = plan(dispatch, date="2026-11-18")
    assert ("08:30", "08:50", "Leitura", True) in slots
    assert not any(title == "Dormir" for _, _, title, _ in slots)
