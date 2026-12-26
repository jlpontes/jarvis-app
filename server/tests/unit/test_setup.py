"""Primeiros passos. FIXED_NOW é terça-feira, 17/11/2026."""

from typing import Any

import pytest

from tests.conftest import Dispatch

GYM = {"name": "Academia", "unit": "minutes", "target": 60, "min_target": 30, "weekly_target": 3}
SPORT = {"name": "Esporte", "unit": "minutes", "target": 60, "weekly_target": 1, "where": "weekend"}
PILLS = {"name": "Suplementos"}
DAY = {"wake": "07:00", "work_start": "09:00", "work_end": "18:00", "sleep": "23:00"}


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def states(dispatch: Dispatch) -> dict[str, str]:
    return {str(s.key): str(s.state) for s in ok(dispatch, "inicio", "passos").data.steps}


def test_everything_is_missing_at_first(dispatch: Dispatch) -> None:
    data = ok(dispatch, "inicio", "passos").data
    assert data.left == len(data.steps) == 7 and not data.hidden
    assert set(states(dispatch).values()) == {"todo"}


@pytest.mark.parametrize(
    ("key", "module", "action", "args"),
    [
        ("income", "planejamento", "nova_conta",
         {"name": "Salário", "amount": 3000, "day": 5, "kind": "income"}),
        ("bills", "planejamento", "nova_conta", {"name": "Internet", "amount": 100, "day": 5}),
        ("classes", "agenda", "criar",
         {"title": "Cálculo", "date": "2026-11-17", "weekly": True, "until": "2026-12-15"}),
        ("reserve", "planejamento", "atualizar_liberdade", {"reserve": 5000}),
        ("investments", "investimentos", "novo", {"name": "CDB", "rate": 100, "balance": 10}),
        ("routine", "rotina", "salvar_modo",
         {"id": 1, "name": "Normal", "items": [{"title": "Trabalho"}]}),
    ],
)  # fmt: skip
def test_a_step_is_done_by_any_screen(
    dispatch: Dispatch, key: str, module: str, action: str, args: dict[str, Any]
) -> None:
    ok(dispatch, module, action, **args)
    assert [k for k, state in states(dispatch).items() if state == "done"] == [key]


def test_skip_and_hide_can_go_back(dispatch: Dispatch) -> None:
    assert ok(dispatch, "inicio", "pular", key="statement").data.left == 6
    assert states(dispatch)["statement"] == "skipped"
    assert "Fatura" not in ok(dispatch, "inicio", "passos").message
    assert ok(dispatch, "inicio", "pular", key="statement", skip=False).data.left == 7
    assert ok(dispatch, "inicio", "esconder").data.hidden
    assert not ok(dispatch, "inicio", "esconder", hide=False).data.hidden


def test_the_first_routine(dispatch: Dispatch) -> None:
    ok(dispatch, "inicio", "montar_rotina", **DAY, habits=[GYM, SPORT, PILLS])
    modes = {m.name: m.items for m in ok(dispatch, "rotina", "configuracao").data.modes}
    titles = {name: [i.title for i in items] for name, items in modes.items()}
    assert titles == {
        "Normal": ["Acordar", "Trabalho", "Dormir", "Academia", "Suplementos"],
        "Aula": ["Acordar", "Trabalho", "Dormir", "Academia", "Suplementos"],
        "Viagem": ["Academia", "Suplementos"],
        "Caótico": ["Acordar", "Trabalho", "Dormir", "Academia", "Suplementos"],
        "Fim de semana": ["Academia", "Esporte", "Suplementos"],
    }
    goals = {name: next(i.target for i in items if i.title == "Academia")
             for name, items in modes.items()}  # fmt: skip
    assert goals == {"Normal": 60, "Aula": 30, "Viagem": 30, "Caótico": 30, "Fim de semana": 60}
    assert states(dispatch)["routine"] == "done"
    assert "já tem uma rotina" in dispatch("inicio", "montar_rotina", habits=[GYM]).message


def test_a_bad_routine_leaves_nothing_behind(dispatch: Dispatch) -> None:
    late = {**DAY, "work_end": "08:00"}
    assert not dispatch("inicio", "montar_rotina", **late, habits=[GYM]).ok
    assert "mesmo nome" in dispatch("inicio", "montar_rotina", habits=[GYM, GYM]).message
    assert not dispatch("inicio", "montar_rotina", habits=[{**GYM, "target": None}]).ok
    config = ok(dispatch, "rotina", "configuracao").data
    assert config.habits == [] and not any(m.items for m in config.modes)


def test_the_night_shift_crosses_midnight(dispatch: Dispatch) -> None:
    ok(dispatch, "inicio", "montar_rotina", work_start="22:00", work_end="06:00", habits=[])
    modes = ok(dispatch, "rotina", "configuracao").data.modes
    work = [(i.start_time, i.end_time) for i in modes[0].items]
    assert sorted(work) == [("00:00", "06:00"), ("22:00", "23:59")]


def test_a_weekly_appointment_is_not_a_semester(dispatch: Dispatch) -> None:
    ok(dispatch, "agenda", "criar", title="Terapia", date="2026-11-17", weekly=True)
    assert states(dispatch)["classes"] == "todo"


def test_a_known_habit_takes_the_new_choices(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Academia", unit="minutes", weekly_target=2)
    ok(dispatch, "inicio", "montar_rotina", habits=[GYM])
    [gym] = ok(dispatch, "rotina", "configuracao").data.habits
    assert gym.weekly_target == 3
