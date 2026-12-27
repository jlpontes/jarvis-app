"""Rotina: modos, hábitos, semana e Norte. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import UTC, date, datetime
from typing import Any

import pytest

from jarvis.assistant.guards import quantities_in
from jarvis.modules.routine.models import DayPlan, Level
from tests.conftest import Dispatch

NORMAL, CLASS, TRAVEL, CHAOTIC, WEEKEND = 1, 2, 3, 4, 5


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 11, day, hour + 3, tzinfo=UTC)


class Routine:
    """Uma rotina de exemplo: suplementos, academia 3x por semana, estudo (Norte) e leitura."""

    def __init__(self, dispatch: Dispatch) -> None:
        self.dispatch = dispatch
        self.ok("salvar_habito", name="Suplementos", note="Creatina")
        self.ok("salvar_habito", name="Academia", unit="minutes", weekly_target=3)
        self.ok("salvar_habito", name="Estudo", unit="minutes", north=True)
        self.ok("salvar_habito", name="Leitura", unit="pages")
        self.ok(
            "salvar_modo",
            id=NORMAL,
            name="Normal",
            items=[
                {"habit_id": 1},
                {"habit_id": 3, "start_time": "20:00", "end_time": "21:00", "target": 60,
                 "min_target": 20},
                {"title": "Trabalho", "start_time": "09:00", "end_time": "18:00"},
                {"habit_id": 2, "start_time": "18:00", "target": 60, "min_target": 30},
            ],
        )  # fmt: skip
        self.ok("salvar_modo", id=CHAOTIC, name="Caótico", items=[{"habit_id": 3, "target": 20}])

    def ok(self, action: str, **args: Any) -> Any:
        response = self.dispatch("rotina", action, **args)
        assert response.ok, response.message
        return response

    def error(self, action: str, **args: Any) -> str:
        response = self.dispatch("rotina", action, **args)
        assert not response.ok
        return response.message

    def day(self, **args: Any) -> DayPlan:
        return self.ok("dia", **args).data

    def level(self, name: str, **args: Any) -> Level:
        return next(i.level for i in self.day(**args).items if i.title == name)


@pytest.fixture
def routine(dispatch: Dispatch) -> Routine:
    return Routine(dispatch)


def test_starts_empty_with_editable_modes(dispatch: Dispatch) -> None:
    config: Any = dispatch("rotina", "configuracao").data
    assert [m.name for m in config.modes] == [
        "Normal",
        "Aula",
        "Viagem",
        "Caótico",
        "Fim de semana",
    ]
    assert config.habits == [] and config.north is None  # nada pessoal vem no código
    plan: Any = dispatch("rotina", "dia")
    assert plan.data.items == [] and "preencha" in plan.message


def test_day_in_clock_order(routine: Routine) -> None:
    plan = routine.day()
    assert [i.title for i in plan.items] == ["Trabalho", "Academia", "Estudo", "Suplementos"]
    assert (plan.kept, plan.expected) == (0, 3)  # Trabalho é compromisso, não hábito


def test_one_tap_reaches_the_goal_and_is_harmless_twice(routine: Routine) -> None:
    routine.ok("registrar", habit="estudo")
    plan = routine.ok("registrar", habit="estudo").data
    study = next(i for i in plan.items if i.title == "Estudo")
    assert (study.amount, study.level) == (60, Level.full)
    assert plan.kept == 1


def test_minimum_keeps_the_habit(routine: Routine) -> None:
    response = routine.ok("registrar", habit="Estudo", minimum=True)
    assert response.message == "Estudo: mínimo mantido, 20 min."
    assert response.data.kept == 1


def test_amounts_add_up(routine: Routine) -> None:
    routine.ok("registrar", habit="Estudo", amount=10)
    assert routine.level("Estudo") is Level.started
    routine.ok("registrar", habit="Estudo", amount=15)
    assert routine.level("Estudo") is Level.kept
    routine.ok("registrar", habit="Estudo", amount=35)
    assert routine.level("Estudo") is Level.full


def test_correct_sets_the_total_and_zero_erases(routine: Routine) -> None:
    routine.ok("registrar", habit="Estudo")
    routine.ok("corrigir", habit="Estudo", amount=40)
    assert next(i.amount for i in routine.day().items if i.title == "Estudo") == 40
    routine.ok("corrigir", habit="Estudo", amount=0)
    assert routine.level("Estudo") is Level.none


def test_without_minimum_any_amount_keeps(routine: Routine) -> None:
    routine.ok("modo", mode="caotico")  # sem acento também serve
    routine.ok("registrar", habit="Estudo", amount=5)
    assert routine.level("Estudo") is Level.kept


def test_habit_outside_the_mode_is_a_bonus(routine: Routine) -> None:
    assert "não tem meta" in routine.error("registrar", habit="Leitura")
    plan = routine.ok("registrar", habit="Leitura", amount=5).data
    assert plan.items[-1].title == "Leitura" and plan.items[-1].level is Level.full


def test_future_days_wait(routine: Routine) -> None:
    assert "não chegou" in routine.error("registrar", habit="Estudo", date="2026-11-18")
    routine.ok("registrar", habit="Estudo", date="2026-11-16")
    assert routine.level("Estudo", date="2026-11-16") is Level.full
    assert routine.level("Estudo") is Level.none


def test_unknown_habit_lists_the_known_ones(routine: Routine) -> None:
    message = routine.error("registrar", habit="natação")
    assert "Suplementos (Creatina), Academia" in message


def test_weekly_goal_met_becomes_optional(routine: Routine) -> None:
    for day in ("2026-11-16", "2026-11-17", "2026-11-18"):
        routine.ok("registrar", habit="Academia", minimum=True, date=day, now=at(20))
    plan = routine.day(now=at(20))
    gym = next(i for i in plan.items if i.title == "Academia")
    assert gym.optional and (gym.week_count, gym.weekly_target) == (3, 3)
    assert plan.expected == 2
    # O terceiro treino, no próprio dia, conta; e a segunda seguinte começa do zero.
    assert routine.day(now=at(18)).kept == 1
    assert routine.day(now=at(23)).expected == 3


# --- Que modo vale ---


def mode(routine: Routine, day: str) -> tuple[str, str]:
    plan = routine.day(date=day)
    return plan.mode_name, plan.mode_source.value


def test_semester_beats_week_and_choice_beats_all(routine: Routine) -> None:
    assert mode(routine, "2026-11-21") == ("Fim de semana", "rule")
    routine.ok(
        "salvar_regra",
        mode_id=CLASS,
        label="2026.2",
        weekdays=[1, 3, 5],
        start_date="2026-08-01",
        end_date="2026-11-30",
    )
    assert mode(routine, "2026-11-17") == ("Aula", "rule")
    assert mode(routine, "2026-11-18") == ("Normal", "default")
    assert mode(routine, "2026-11-21") == ("Aula", "rule")  # sábado letivo
    assert mode(routine, "2026-12-05") == ("Fim de semana", "rule")  # o semestre acabou
    routine.ok("modo", mode="Viagem", date="2026-11-17", until="2026-11-19")
    assert mode(routine, "2026-11-19") == ("Viagem", "chosen")
    routine.ok("modo_automatico", date="2026-11-17", until="2026-11-19")
    assert mode(routine, "2026-11-17") == ("Aula", "rule")


def test_changing_the_mode_reviews_what_was_done_that_day(routine: Routine) -> None:
    routine.ok("registrar", habit="Estudo", amount=19)
    assert routine.level("Estudo") is Level.started
    routine.ok("modo", mode="Caótico")
    assert routine.level("Estudo") is Level.kept


def test_new_goals_do_not_rewrite_the_past(routine: Routine) -> None:
    routine.ok("registrar", habit="Estudo", date="2026-11-16")
    items = [{"habit_id": 3, "target": 120, "min_target": 90}]
    routine.ok("salvar_modo", id=NORMAL, name="Normal", items=items)
    assert routine.level("Estudo", date="2026-11-16") is Level.full


def test_mode_range_limits(routine: Routine) -> None:
    assert "depois do primeiro" in routine.error("modo", mode="Viagem", until="2026-11-01")
    assert "demais" in routine.error("modo", mode="Viagem", until="2027-11-01")
    assert "Normal, Aula" in routine.error("modo", mode="retiro")


def test_a_vacation_uses_the_travel_mode_unless_there_is_one(routine: Routine) -> None:
    assert "Viagem" in routine.ok("modo", mode="Férias").message
    routine.ok("salvar_modo", name="Férias", items=[])
    assert "Férias" in routine.ok("modo", mode="férias").message


# --- Semana e Norte ---


def test_week_and_north(routine: Routine) -> None:
    routine.ok("norte", text="Autonomia")
    routine.ok("registrar", habit="Estudo", amount=90, date="2026-10-31")
    routine.ok("registrar", habit="Estudo", amount=60, date="2026-11-03")
    routine.ok("registrar", habit="Estudo", amount=45)
    routine.ok("registrar", habit="Academia")  # não é do Norte
    data = routine.ok("semana").data
    assert data.start == date(2026, 11, 16) and len(data.days) == 7
    assert data.north.model_dump() == {
        "text": "Autonomia",
        "week_minutes": 45,
        "month_minutes": 105,
        "total_minutes": 195,
    }
    study = next(h for h in data.habits if h.name == "Estudo")
    assert study.count == 1 and study.levels[1] is Level.kept
    assert [d.mode_name for d in data.days][-2:] == ["Fim de semana"] * 2


# --- Ajustes ---


def test_archiving_keeps_history_and_recreating_brings_it_back(routine: Routine) -> None:
    routine.ok("registrar", habit="Estudo")
    routine.ok("arquivar_habito", id=3)
    assert all(i.title != "Estudo" for i in routine.day().items)
    assert routine.ok("semana").data.north.total_minutes == 60
    config = routine.ok("salvar_habito", name="Estudo", unit="minutes", north=True).data
    assert [h.id for h in config.habits] == [1, 2, 3, 4]


def test_settings_refuse_nonsense(routine: Routine) -> None:
    assert "Já existe" in routine.error("salvar_habito", name="ACADEMIA")
    assert "medida não pode mudar" in routine.error("salvar_habito", id=3, name="Estudo")
    assert "padrão" in routine.error("remover_modo", id=NORMAL)
    cases: list[tuple[dict[str, Any], str]] = [
        ({"habit_id": 3}, "Falta a meta"),
        ({"habit_id": 99, "target": 1}, "não encontrado"),
        ({"title": "x", "habit_id": 3}, "hábito ou um compromisso"),
        ({"title": "x", "start_time": "10:00", "end_time": "09:00"}, "depois do começo"),
        ({"habit_id": 3, "target": 10, "min_target": 20}, "maior que a meta"),
    ]
    for item, message in cases:
        assert message in routine.error("salvar_modo", name="Novo", items=[item])
    twice = [{"habit_id": 1}, {"habit_id": 1}]
    assert "duas vezes" in routine.error("salvar_modo", name="Novo", items=twice)
    assert "começo e o fim" in routine.error(
        "salvar_regra", mode_id=1, weekdays=[1], start_date="2026-11-01"
    )
    assert "dia da semana" in routine.error("salvar_regra", mode_id=1, weekdays=[])


def test_removing_a_mode_takes_its_rules_and_days(routine: Routine) -> None:
    routine.ok("modo", mode="Viagem")
    config = routine.ok("remover_modo", id=TRAVEL).data
    assert all(m.id != TRAVEL for m in config.modes)
    assert mode(routine, "2026-11-17") == ("Normal", "default")


def test_rule_can_be_removed(routine: Routine) -> None:
    routine.ok("remover_regra", id=1)
    assert mode(routine, "2026-11-21") == ("Normal", "default")
    assert "não encontrada" in routine.error("remover_regra", id=1)


def test_morning_summary_mentions_the_routine(routine: Routine) -> None:
    routine.ok("registrar", habit="Suplementos")
    summary: Any = routine.dispatch("avisos", "resumo")
    assert summary.data.habits == ["Academia", "Estudo"]
    assert "Modo Normal. Hábitos em aberto: Academia, Estudo." in summary.message


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("estudei 40 minutos", 40),
        ("estudei 1h30", 90),
        ("estudei uma hora", 60),
        ("estudei 2 horas e meia", 150),
        ("estudei meia hora", 30),
        ("estudei uma hora e meia", 90),
        ("li dez páginas", 10),
        ("treinei 1,5 h", 90),
    ],
)
def test_said_quantities(text: str, amount: int) -> None:
    assert amount in quantities_in(text)


def test_a_goal_changes_where_it_is_the_usual_one(routine: Routine) -> None:
    changed = routine.ok("meta", habit="estudo", amount=90, per_week=5)
    assert changed.message == "Estudo: 90 min por dia, 5x por semana."
    goals = {
        mode.name: (item.target, item.min_target)
        for mode in changed.data.modes
        for item in mode.items
        if item.habit_id == 3
    }
    assert goals == {"Normal": (90, 20), "Caótico": (20, None)}
    normal = next(m for m in changed.data.modes if m.name == "Normal")
    assert [i.title for i in normal.items] == ["Trabalho", "Academia", "Estudo", "Suplementos"]
    small = routine.ok("meta", habit="Estudo", amount=10).data
    study = next(i for m in small.modes if m.name == "Normal" for i in m.items if i.habit_id == 3)
    assert (study.target, study.min_target) == (10, 10)
    assert next(h for h in small.habits if h.name == "Estudo").weekly_target == 5


def test_a_goal_that_makes_no_sense(routine: Routine) -> None:
    assert "feito ou não feito" in routine.error("meta", habit="Suplementos", amount=2)
    assert "nenhum modo" in routine.error("meta", habit="Leitura", amount=20)
    assert "Diga a meta" in routine.error("meta", habit="Estudo")


def test_a_new_habit_by_talking(routine: Routine) -> None:
    made = routine.ok("novo_habito", name="corrida", per_week=2)
    assert made.message == "Hábito novo no modo Normal: Corrida (2x por semana)."
    normal = next(m for m in made.data.modes if m.name == "Normal")
    assert [i.title for i in normal.items][-1] == "Corrida"
    assert next(i.title for i in normal.items) == "Trabalho"
    routine.ok("registrar", habit="corrida")
    assert "Já existe" in routine.error("novo_habito", name="Corrida")
    timed = routine.ok("novo_habito", name="Meditação", amount=10).data
    item = next(i for m in timed.modes for i in m.items if i.title == "Meditação")
    assert item.target == 10
    assert "Falta a meta" in routine.error("novo_habito", name="Violão", unit="minutes")
