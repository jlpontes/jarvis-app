"""Treino: leitura do backup do GymApp. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.conftest import Dispatch


def ms(day: int, hour: int = 18, month: int = 11) -> int:
    """Hora de São Paulo em milissegundos, como o GymApp grava."""
    return int(datetime(2026, month, day, hour, tzinfo=UTC).timestamp() * 1000) + 3 * 3_600_000


def session(sid: str, day: int, minutes: int | None = 60, **more: Any) -> dict[str, Any]:
    start = ms(day)
    done = {"load": 20, "reps": 10, "done": True}
    raw: dict[str, Any] = {
        "id": sid,
        "workoutId": "a",
        "workoutName": "Ficha A",
        "startedAt": start,
        "blocks": [
            {"warmup": True, "exercises": [{"exerciseId": "x", "sets": [done]}]},
            {"exercises": [{"exerciseId": "y", "sets": [done, done, {**done, "done": False}]}]},
        ],
        **more,
    }
    if minutes is not None:
        raw["finishedAt"] = start + minutes * 60_000
    return raw


def backup(*sessions: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {
        "version": 3,
        "format": "gymapp-backup",
        "exportedAt": "2026-11-17T12:00:00.000Z",
        "sessions": list(sessions),
        "body": [],
        "settings": {"weeklyGoal": 3},
        **more,
    }


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def test_import_twice_does_not_duplicate(dispatch: Dispatch) -> None:
    data = backup(session("s1", 13), session("s2", 16, minutes=45))
    first = ok(dispatch, "treino", "importar", backup=data)
    assert first.message == "2 treinos novos."
    assert first.data.total == 2
    assert [(s.name, s.minutes, s.sets) for s in first.data.recent] == [
        ("Ficha A", 45, 2),  # aquecimento e série não feita ficam fora
        ("Ficha A", 60, 2),
    ]
    assert [w.sessions for w in first.data.weeks[-2:]] == [1, 1]
    again = ok(dispatch, "treino", "importar", backup=data)
    assert again.message == "Tudo já estava aqui." and again.data.total == 2


def test_skips_what_is_not_a_finished_workout(dispatch: Dispatch) -> None:
    empty = session("vazio", 12, blocks=[])
    future = session("futuro", 20)
    data = backup(session("aberto", 13, minutes=None), empty, future, session("longo", 14, 900))
    result = ok(dispatch, "treino", "importar", backup=data).data
    assert [(s.id, s.minutes) for s in result.recent] == [("longo", 240)]


def test_late_workout_stays_on_the_local_day(dispatch: Dispatch) -> None:
    late = session("tarde", 16, None, startedAt=ms(16, 22), finishedAt=ms(16, 23))
    result = ok(dispatch, "treino", "importar", backup=backup(late)).data
    assert result.recent[0].date.isoformat() == "2026-11-16"  # em UTC já é dia 17


def test_weight_compares_with_four_weeks_before(dispatch: Dispatch) -> None:
    body = [
        {"id": "b1", "date": ms(10, month=10), "weight": 80.0},
        {"id": "b2", "date": ms(16), "weight": 78.5, "waist": 84},
        {"id": "b3", "date": ms(17, 8), "waist": 83},
    ]
    response = ok(dispatch, "treino", "importar", backup=backup(session("s1", 16), body=body))
    assert response.data.weight_g == 78_500 and response.data.weight_change_g == -1500
    assert "78,5 kg (-1,5 kg" in ok(dispatch, "treino", "resumo").message


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"oi": 1}, "parece um backup do GymApp"),
        (backup(version=4), "mais novo"),
        ({"version": 3, "sessions": [{"id": "s"}]}, "parece um backup do GymApp"),
    ],
)
def test_refuses_other_files(dispatch: Dispatch, data: dict[str, Any], message: str) -> None:
    response = dispatch("treino", "importar", backup=data)
    assert not response.ok and message in response.message
    assert ok(dispatch, "treino", "resumo").data.total == 0


def test_first_backup_format_has_no_version(dispatch: Dispatch) -> None:
    old = {"exportedAt": "2026-11-01T12:00:00.000Z", "sessions": [session("s1", 3)]}
    assert ok(dispatch, "treino", "importar", backup=old).data.total == 1


def test_workouts_register_the_linked_habit(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Academia", unit="minutes", weekly_target=3)
    ok(dispatch, "rotina", "salvar_habito", name="Leitura", unit="pages")
    ok(dispatch, "treino", "importar", backup=backup(session("s1", 16, minutes=50)))
    week = ok(dispatch, "rotina", "semana").data
    assert week.habits[0].count == 0  # nada muda antes de a pessoa ligar

    ok(dispatch, "treino", "ligar_habito", habit_id=1)
    assert ok(dispatch, "rotina", "semana").data.habits[0].count == 1  # vale para trás

    ok(dispatch, "rotina", "corrigir", habit="1", amount=90, date="2026-11-17")
    data = backup(session("s1", 16, minutes=50), session("s2", 17, minutes=40))
    ok(dispatch, "treino", "importar", backup=data)
    checkins = ok(dispatch, "rotina", "semana").data.habits[0]
    assert checkins.count == 2
    day = ok(dispatch, "rotina", "dia", date="2026-11-17").data
    assert next(i.amount for i in day.items if i.habit_id == 1) == 90  # nunca diminui

    refused = dispatch("treino", "ligar_habito", habit_id=2)
    assert not refused.ok and "minutos" in refused.message
    assert ok(dispatch, "treino", "ligar_habito", habit_id=None).data.habit_id is None


def test_archived_habit_is_no_longer_linked(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Academia")
    ok(dispatch, "treino", "ligar_habito", habit_id=1)
    ok(dispatch, "rotina", "arquivar_habito", id=1)
    assert (
        ok(dispatch, "treino", "importar", backup=backup(session("s1", 16))).data.habit_id is None
    )


def test_import_again_keeps_what_the_person_corrected(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Academia", unit="minutes")
    ok(dispatch, "treino", "ligar_habito", habit_id=1)
    ok(dispatch, "treino", "importar", backup=backup(session("s1", 13)))
    ok(dispatch, "rotina", "corrigir", habit="Academia", amount=20, date="2026-11-13")
    older = backup(session("s1", 13), session("s2", 16), exportedAt="2026-11-01T12:00:00.000Z")
    data = ok(dispatch, "treino", "importar", backup=older).data
    assert data.exported_at.day == 17  # um arquivo antigo não volta o relógio

    def minutes(day: str) -> int:
        items = ok(dispatch, "rotina", "dia", date=day).data.items
        return sum(i.amount for i in items)

    assert (minutes("2026-11-13"), minutes("2026-11-16")) == (20, 60)


def test_next_workout_shows_up_in_the_plan(dispatch: Dispatch) -> None:
    days = [(2, "A"), (4, "B"), (9, "A"), (11, "B")]
    data = backup(*(session(f"s{d}", d, workoutName=f"Ficha {n}") for d, n in days))
    training = ok(dispatch, "treino", "importar", backup=data)
    assert training.data.next_name == "Ficha A"
    assert "a próxima é Ficha A" in ok(dispatch, "treino", "resumo").message
    ok(dispatch, "rotina", "salvar_habito", name="Academia", unit="minutes")
    ok(dispatch, "treino", "ligar_habito", habit_id=1)
    items = [{"habit_id": 1, "target": 60, "min_target": 60}]
    ok(dispatch, "rotina", "salvar_modo", id=1, name="Normal", items=items)
    assert ok(dispatch, "plano", "dia").data.slots[0].note == "Ficha A"
