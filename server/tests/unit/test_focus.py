"""O foco: um tempo que conta sozinho no hábito."""

from datetime import timedelta
from typing import Any

import pytest

from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.focus.module import FocusModule
from jarvis.modules.notices.module import NoticesModule
from tests.conftest import FIXED_NOW, Dispatch


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, minutes_later: float = 0, **args: Any) -> Any:
        now = FIXED_NOW + timedelta(minutes=minutes_later)
        response = dispatch(module, action, now=now, **args)
        assert response.ok, response.message
        return response

    return run


@pytest.fixture(autouse=True)
def routine(ok: Any) -> None:
    ok("rotina", "salvar_habito", name="Estudo", unit="minutes")
    ok("rotina", "salvar_habito", name="Leitura", unit="pages")
    items = [{"habit_id": 1, "target": 60, "min_target": 20}, {"habit_id": 2, "target": 10}]
    ok("rotina", "salvar_modo", id=1, name="Normal", items=items)


def studied(ok: Any, later: float = 0) -> int:
    return ok("rotina", "dia", later).data.items[0].amount


def test_the_minutes_enter_the_habit_by_themselves(ok: Any) -> None:
    started = ok("foco", "comecar", habit="estudo", minutes=25)
    assert started.message == "Foco em Estudo: 25 min, até as 12:25. Eu aviso no fim."
    assert ok("foco", "agora", 24).data.current.title == "Estudo"
    assert studied(ok, 24) == 0
    assert ok("foco", "agora", 25).data.current is None
    ok("foco", "agora", 26)
    assert studied(ok, 26) == 25


def test_ending_early_counts_only_what_passed(ok: Any) -> None:
    ok("foco", "comecar", habit="Estudo", minutes=50, title="Lista de cálculo")
    done = ok("foco", "terminar", 12.9)
    assert (done.data.title, done.data.done) == ("Lista de cálculo", 12)
    assert studied(ok, 13) == 12
    ok("foco", "comecar", 20, habit="Estudo", minutes=50)
    assert ok("foco", "terminar", 20.5).message == "Menos de um minuto: não anotei nada."
    assert studied(ok, 21) == 12


def test_giving_up_writes_nothing(ok: Any, dispatch: Dispatch) -> None:
    ok("foco", "comecar", habit="Estudo", minutes=50)
    ok("foco", "descartar", 30)
    assert studied(ok, 60) == 0
    assert not dispatch("foco", "terminar").ok


def test_the_usual_length_is_what_is_missing(ok: Any) -> None:
    ok("rotina", "registrar", habit="Estudo", amount=20)
    assert ok("foco", "comecar", habit="Estudo").data.current.minutes == 40
    ok("foco", "descartar")
    ok("rotina", "registrar", habit="Estudo", amount=60)
    assert ok("foco", "comecar", habit="Estudo").data.current.minutes == 50


def test_only_one_at_a_time_and_only_minutes(ok: Any, dispatch: Dispatch) -> None:
    assert "não é medido em minutos" in dispatch("foco", "comecar", habit="Leitura").message
    ok("foco", "comecar", title="Arrumar a mesa", minutes=10)
    second = dispatch("foco", "comecar", habit="Estudo")
    assert not second.ok and "Arrumar a mesa" in second.message
    assert ok("foco", "terminar", 10).message == "Já tinha acabado: 10 min anotados."
    assert studied(ok, 11) == 0  # um assunto solto não entra em hábito nenhum


def test_a_subject_with_the_name_of_a_habit_is_the_habit(ok: Any) -> None:
    assert ok("foco", "comecar", title="estudo", minutes=10).data.current.habit_id == 1


def test_after_midnight_it_counts_on_the_day_it_began(ok: Any) -> None:
    ok("foco", "comecar", 11 * 60 + 40, habit="Estudo", minutes=30)  # 23:40
    ok("foco", "agora", 12 * 60 + 30)
    assert ok("rotina", "dia", 13 * 60, date="2026-11-17").data.items[0].amount == 30


def test_two_screens_do_not_count_twice(
    ok: Any, registry: ModuleRegistry, db: Database, settings: Settings
) -> None:
    focus = ok("foco", "comecar", habit="Estudo", minutes=10).data.current
    module = registry.get("foco")
    assert isinstance(module, FocusModule)
    ctx = Context.create(db, settings.zone, FIXED_NOW + timedelta(minutes=10))
    for _ in range(2):  # as duas leram o foco antes de qualquer uma terminar
        module.close(ctx, focus, 10, alone=True)
    assert studied(ok, 11) == 10


def test_the_end_is_announced_once(
    ok: Any, registry: ModuleRegistry, db: Database, settings: Settings
) -> None:
    ok("foco", "comecar", habit="Estudo", minutes=25)
    shown: list[tuple[str, str]] = []
    module = registry.get("foco")
    assert isinstance(module, FocusModule)
    notices = NoticesModule(lambda title, text: shown.append((title, text)), [module.notices])
    for minutes in (10, 25, 26, 27):
        ctx = Context.create(db, settings.zone, FIXED_NOW + timedelta(minutes=minutes))
        notices.deliver_due(ctx)
    ended = [text for title, text in shown if title == "O foco acabou"]
    assert ended == ["25 min de Estudo. Já anotei na rotina. Hora de uma pausa."]
    assert studied(ok, 28) == 25


def test_the_assistant_knows_there_is_a_focus(
    ok: Any, registry: ModuleRegistry, db: Database, settings: Settings
) -> None:
    ok("foco", "comecar", habit="Estudo", minutes=25)
    ctx = Context.create(db, settings.zone, FIXED_NOW + timedelta(minutes=5))
    module = registry.get("foco")
    assert module is not None
    assert module.ai_context(ctx) == "Foco em andamento: Estudo, das 12:00 às 12:25"
