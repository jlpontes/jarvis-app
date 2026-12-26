"""O aviso na hora do hábito e os treinos que ainda cabem na semana."""

from datetime import date, datetime, timedelta
from typing import Any

import pytest

from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.modules.routine.module import RoutineModule
from tests.conftest import FIXED_NOW, Dispatch

MORNING = FIXED_NOW - timedelta(hours=5)  # terça, 17/11/2026, 07:00


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, *, now: datetime = FIXED_NOW, **args: Any) -> Any:
        response = dispatch(module, action, now=now, **args)
        assert response.ok, response.message
        return response

    return run


def modes(ok: Any, *items: dict[str, Any], now: datetime = MORNING) -> None:
    for mode_id, name in ((1, "Normal"), (5, "Fim de semana")):
        ok("rotina", "salvar_modo", id=mode_id, name=name, items=list(items), now=now)


# O aviso


@pytest.fixture
def due(db: Database, settings: Settings) -> Any:
    def run(clock: str, day: int = 17) -> list[tuple[str, str, str]]:
        now = datetime.fromisoformat(f"2026-11-{day}T{clock}:00-03:00")
        return list(RoutineModule().notices(Context.create(db, settings.zone, now)))

    return run


def supplements(ok: Any, **more: Any) -> None:
    args = {"name": "Suplementos", "note": "Creatina e vitamina D", "remind_at": "8h", **more}
    ok("rotina", "salvar_habito", now=MORNING, **args)
    modes(ok, {"habit_id": 1, "target": 1})


def test_a_habit_reminds_until_it_is_done(ok: Any, due: Any) -> None:
    supplements(ok)
    assert due("07:59") == []
    text = "Suplementos (Creatina e vitamina D)"
    assert due("08:00") == [("habit:1:2026-11-17", "Lembrete das 08:00", text)]
    assert due("10:01") == []  # tarde demais: só incomodaria
    ok("rotina", "registrar", habit="Suplementos", now=MORNING)
    assert due("08:00") == []
    assert len(due("08:00", day=18)) == 1


def test_it_is_silent_when_the_day_does_not_ask(ok: Any, due: Any) -> None:
    supplements(ok, weekly_target=1)
    ok("rotina", "registrar", habit="Suplementos", now=MORNING)
    assert due("08:00", day=18) == []  # a meta da semana já foi
    ok("rotina", "salvar_modo", id=3, name="Viagem", items=[], now=MORNING)
    ok("rotina", "modo", mode="Viagem", date="2026-11-24", now=MORNING)
    assert due("08:00", day=24) == []


def test_an_hour_that_had_already_passed_waits_for_tomorrow(ok: Any, due: Any) -> None:
    supplements(ok, remind_at=None)
    late = MORNING + timedelta(hours=2)  # 09:00
    done = ok("rotina", "lembrar", habit="suplementos", time="08:00", now=late)
    assert done.message == "Lembro de Suplementos às 08:00, se ainda faltar."
    assert due("09:01") == []
    assert len(due("08:00", day=18)) == 1
    # Salvar o hábito de novo, com a mesma hora, não é escolher de novo.
    again = {"id": 1, "name": "Vitaminas", "remind_at": "08:00"}
    ok("rotina", "salvar_habito", **again, now=MORNING + timedelta(days=1, hours=2))
    assert len(due("09:30", day=18)) == 1
    ok("rotina", "lembrar", habit="Vitaminas", time=None)
    assert due("08:00", day=19) == []


# A semana


@pytest.fixture
def gym(ok: Any) -> None:
    ok("rotina", "salvar_habito", name="Academia", unit="minutes", weekly_target=3)
    ok("rotina", "salvar_habito", name="Cardio leve", weekly_target=1)
    ok("rotina", "salvar_habito", name="Leitura", unit="pages", weekly_target=5)
    modes(
        ok,
        {"habit_id": 1, "target": 60, "min_target": 30},
        {"habit_id": 2, "target": 1},
        {"habit_id": 3, "target": 10},
    )


def offers(ok: Any, now: datetime = FIXED_NOW) -> list[Any]:
    found = ok("sugestoes", "listar", now=now).data
    return [s for s in found if s.key == "week"]


def agenda(ok: Any) -> list[tuple[str, date, str, str]]:
    found = ok("agenda", "ver", start="2026-11-16", days=7).data.events
    return [(e.title, e.date, e.start_time, e.end_time) for e in found]


@pytest.mark.usefixtures("gym")
def test_what_is_missing_finds_a_day_in_the_week(ok: Any) -> None:
    ok("agenda", "criar", title="Inglês", date="2026-11-17", start_time="18:00", end_time="19:00")
    (offer,) = offers(ok)
    assert offer.title == "Ainda dá para encaixar nesta semana"
    ok("sugestoes", "aceitar", key=offer.key)
    # Espaçados, um por dia, depois do expediente; na terça, depois do inglês.
    marked = [e for e in agenda(ok) if e[0] != "Inglês"]
    academia = [e for e in marked if e[0] == "Academia"]
    assert academia[0] == ("Academia", date(2026, 11, 17), "19:00", "20:00")
    assert [e[1].day for e in academia] == [17, 19, 22]
    assert academia[-1][2] == "09:00"  # domingo não tem expediente
    (cardio,) = [e for e in marked if e[0] == "Cardio leve"]
    assert cardio[1] not in [e[1] for e in academia]
    assert offers(ok) == []

    ok("sugestoes", "desfazer", key=offer.key)
    assert [e[0] for e in agenda(ok)] == ["Inglês"]
    assert offers(ok, FIXED_NOW + timedelta(days=6)) == []
    assert len(offers(ok, FIXED_NOW + timedelta(days=7))) == 1
    ok("sugestoes", "dispensar", key="week", forever=True)
    assert offers(ok, FIXED_NOW + timedelta(days=30)) == []


@pytest.mark.usefixtures("gym")
def test_undoing_after_deleting_one_removes_the_others(ok: Any) -> None:
    (offer,) = offers(ok)
    ok("sugestoes", "aceitar", key=offer.key)
    first = ok("agenda", "ver", start="2026-11-16", days=7).data.events[0]
    ok("agenda", "remover", id=first.id)
    ok("sugestoes", "desfazer", key=offer.key)
    assert agenda(ok) == []


@pytest.mark.usefixtures("gym")
def test_it_counts_what_is_done_or_already_has_an_hour(ok: Any) -> None:
    ok("rotina", "registrar", habit="Cardio leve")
    ok("rotina", "registrar", habit="Academia", amount=60, date="2026-11-16")
    ok("agenda", "criar", title="Academia com a Bia", date="2026-11-18", start_time="19:00")
    (offer,) = offers(ok)
    assert "Cardio" not in offer.detail and offer.detail.count("às") == 1
    ok("agenda", "criar", title="Academia", date="2026-11-20", start_time="19:00")
    assert offers(ok) == []


def test_a_habit_with_an_hour_in_the_routine_needs_no_help(ok: Any) -> None:
    ok("rotina", "salvar_habito", name="Academia", unit="minutes", weekly_target=3)
    modes(ok, {"habit_id": 1, "target": 60, "start_time": "18:30"})
    assert offers(ok) == []


@pytest.mark.usefixtures("gym")
def test_the_day_plan_does_not_place_it_twice(ok: Any) -> None:
    ok("agenda", "criar", title="Academia", date="2026-11-17", start_time="19:00")
    plan = ok("plano", "dia").data
    assert [s.title for s in plan.slots].count("Academia") == 1
