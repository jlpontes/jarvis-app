"""Avisos na hora certa e resumo do dia. Nada aparece na tela: quem mostra é uma lista."""

import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from jarvis.api.loop import Loop
from jarvis.core.command import Command
from jarvis.core.config import Environment, Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules import build_registry
from jarvis.modules.agenda.module import AgendaModule
from jarvis.modules.cards.module import CardsModule
from jarvis.modules.finance.module import FinanceModule
from jarvis.modules.learning.module import LearningModule
from jarvis.modules.notices.module import NoticesModule
from jarvis.modules.planning.module import PlanningModule
from jarvis.modules.review.module import ReviewModule
from jarvis.modules.routine.module import RoutineModule
from jarvis.modules.tasks.module import TasksModule
from jarvis.modules.training.module import TrainingModule
from tests.conftest import make_settings


class Screen:
    """A tela do Mac de mentira. `broken` = o aviso falha."""

    def __init__(self) -> None:
        self.shown: list[tuple[str, str]] = []
        self.tries = 0
        self.broken = False

    def __call__(self, title: str, text: str) -> None:
        self.tries += 1
        if self.broken:
            raise JarvisError("tela quebrada")
        self.shown.append((title, text))


class World:
    """O Jarvis com um relógio que o teste move. Horas no fuso de São Paulo (UTC-3)."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db, self.tz = db, settings.zone
        self.screen = Screen()
        self.notices = NoticesModule(self.screen)
        self.registry = ModuleRegistry()
        for module in (
            TasksModule(),
            AgendaModule(),
            FinanceModule(),
            PlanningModule(),
            CardsModule(),
            LearningModule(),
            RoutineModule(),
            ReviewModule(),
            TrainingModule(),
            self.notices,
        ):
            self.registry.add(module)
        self.registry.init_all(db)

    def ctx(self, clock: str, day: int = 17) -> Context:
        hour, minute = map(int, clock.split(":"))
        now = datetime(2026, 11, day, hour, minute, tzinfo=self.tz).astimezone(UTC)
        return Context.create(self.db, self.tz, now)

    def do(self, clock: str, module: str, action: str, **args: Any) -> Any:
        cmd = Command(module=module, action=action, args=args)
        response = self.registry.dispatch(cmd, self.ctx(clock))
        assert response.ok, response.message
        return response

    def tick(self, clock: str, day: int = 17) -> list[tuple[str, str]]:
        """Passa o relógio e devolve o que apareceu agora na tela."""
        before = len(self.screen.shown)
        self.notices.deliver_due(self.ctx(clock, day))
        return self.screen.shown[before:]


@pytest.fixture
def world(db: Database, settings: Settings) -> World:
    world = World(db, settings)
    world.do("07:00", "avisos", "desligar")  # cada teste liga se precisar
    return world


def test_task_warns_once_at_its_time(world: World) -> None:
    world.do("10:00", "tarefas", "add", title="Ligar pro banco", due_time="15:00")
    assert world.tick("14:59") == []
    assert world.tick("15:00") == [("Lembrete das 15:00", "Ligar pro banco")]
    assert world.tick("15:01") == [] and world.tick("23:00") == []


def test_done_removed_or_untimed_tasks_stay_quiet(world: World) -> None:
    world.do("10:00", "tarefas", "add", title="feita", due_time="15:00")
    world.do("10:00", "tarefas", "add", title="apagada", due_time="15:00")
    world.do("10:00", "tarefas", "add", title="sem hora", due_date="2026-11-17")
    world.do("11:00", "tarefas", "feito", id=1)
    world.do("11:00", "tarefas", "remover", id=2)
    assert world.tick("15:00") == []


def test_moving_the_time_warns_again(world: World) -> None:
    world.do("10:00", "tarefas", "add", title="Remédio", due_time="15:00")
    assert len(world.tick("15:00")) == 1
    world.do("15:05", "tarefas", "editar", id=1, due_time="16:00")
    assert world.tick("15:10") == []
    assert world.tick("16:00") == [("Lembrete das 16:00", "Remédio")]


def test_mac_was_asleep(world: World) -> None:
    world.do("10:00", "tarefas", "add", title="Remédio", due_time="15:00")
    assert world.tick("17:30") == [("Lembrete das 15:00", "Remédio (era às 15:00)")]
    world.do("17:40", "tarefas", "add", title="Noite", due_time="23:30")
    assert len(world.tick("01:00", day=18)) == 1  # passou da meia-noite


def test_too_late_is_not_worth_it(world: World) -> None:
    world.do("08:00", "tarefas", "add", title="Remédio", due_time="09:00")
    assert world.tick("21:01") == []


def test_task_created_after_its_time_is_not_a_missed_notice(world: World) -> None:
    world.do("16:00", "tarefas", "add", title="x", due_date="2026-11-17", due_time="15:00")
    assert world.tick("16:01") == []


def test_failure_is_retried_a_few_times(world: World) -> None:
    world.do("10:00", "tarefas", "add", title="Remédio", due_time="15:00")
    world.screen.broken = True
    assert world.tick("15:00") == []
    world.screen.broken = False
    assert len(world.tick("15:01")) == 1

    world.do("15:10", "tarefas", "add", title="Outro", due_time="16:00")
    world.screen.broken, world.screen.tries = True, 0
    for minute in range(6):
        world.tick(f"16:0{minute}")
    assert world.screen.tries == 3
    listed = world.do("16:10", "avisos", "listar").data
    assert [(n.text, n.sent_at is not None) for n in listed] == [
        ("Outro", False),
        ("Remédio", True),
    ]


def test_daily_summary(world: World) -> None:
    world.do("07:00", "tarefas", "add", title="Pagar a luz", due_date="2026-11-17")
    world.do("07:00", "tarefas", "add", title="Dentista", due_time="14:00")
    world.do("07:00", "tarefas", "add", title="CNH", due_date="2026-11-10")
    world.do("07:00", "financas", "add", description="Pão", amount=12, date="2026-11-16")
    world.do("07:00", "financas", "add", description="Pão", amount=8)
    world.do("07:00", "financas", "add", description="Salário", amount=100, kind="income")
    world.do("07:00", "avisos", "configurar", summary_time="8h")
    assert world.tick("07:59") == []
    text = "Hoje: 14:00 Dentista, Pagar a luz. 1 tarefa atrasada. Ontem: R$ 12,00 em gastos."
    assert world.tick("08:00") == [("Resumo do dia", text)]
    assert world.tick("08:01") == []

    full = world.do("09:00", "avisos", "resumo")
    assert full.message.splitlines() == [
        "Resumo de terça, 17/11:",
        "Para hoje:",
        "- 14:00 Dentista",
        "- Pagar a luz",
        "Atrasadas:",
        "- CNH (10/11)",
        "Gastos de ontem: R$ 12,00. No mês: R$ 20,00, saldo R$ 80,00.",
    ]


def test_summary_comes_late_but_not_at_night(world: World) -> None:
    world.do("07:00", "avisos", "configurar", summary_time="08:00")
    assert world.tick("11:00") == [("Resumo do dia", "Nada marcado para hoje.")]
    assert world.tick("19:00", day=18) == []
    assert len(world.tick("08:00", day=19)) == 1


def test_summary_counts_what_does_not_fit(world: World) -> None:
    for i in range(5):
        world.do("07:00", "tarefas", "add", title=f"T{i}", due_date="2026-11-17")
    world.do("07:00", "avisos", "configurar", summary_time="08:00")
    assert world.tick("08:00") == [("Resumo do dia", "Hoje: T0, T1, T2 e mais 2.")]


def test_settings(world: World) -> None:
    assert world.do("07:00", "avisos", "configuracao").message == "Resumo do dia desligado."
    world.do("07:00", "avisos", "configurar", summary_time="7:30")
    assert world.do("07:00", "avisos", "configuracao").data.summary_time == "07:30"
    bad = world.registry.dispatch(
        Command(module="avisos", action="configurar", args={}), world.ctx("07:00")
    )
    assert not bad.ok


def test_default_summary_time(registry: ModuleRegistry, dispatch: Any) -> None:
    assert dispatch("avisos", "configuracao").data.summary_time == "08:00"


def test_without_the_mac_hands_the_test_notice_explains(dispatch: Any) -> None:
    response = dispatch("avisos", "testar")
    assert not response.ok and "não estão instaladas" in response.message


@pytest.mark.skipif(sys.platform == "win32", reason="as mãos são só do Mac")
def test_notice_reaches_cpp_with_the_app_path(tmp_path: Path, db: Database, ctx_now: Any) -> None:
    binary, app = tmp_path / "jarvis-mac", tmp_path / "Jarvis.app"
    app.mkdir()
    got = tmp_path / "recebido"
    answer = '{"ok": true, "message": "Aviso enviado.", "data": null}'
    binary.write_text(
        f"#!/bin/sh\n(cat; echo; echo $JARVIS_NOTIFIER_APP) > '{got}'\necho '{answer}'\n"
    )
    binary.chmod(0o700)
    registry = build_registry(binary, app)
    response = registry.dispatch(Command(module="avisos", action="testar"), ctx_now)
    assert response.ok, response.message
    sent, path = got.read_text().splitlines()
    assert '"action": "avisar"' in sent and path == str(app)


@pytest.fixture
def ctx_now(db: Database, settings: Settings) -> Context:
    return Context.create(db, settings.zone)


def test_loop_survives_errors_and_stops(tmp_path: Path, settings: Settings) -> None:
    screen = Screen()
    module = NoticesModule(screen)
    path = tmp_path / "loop.db"
    loop = Loop("avisos", module.deliver_due, path, settings.zone, every=0.02)
    loop.start()  # o banco ainda não tem as tabelas: as primeiras voltas dão erro
    time.sleep(0.1)
    now = datetime.now(UTC)
    with Database.open(path) as db:
        for item in (TasksModule(), AgendaModule(), module):
            item.init(db)
        local = (now - timedelta(minutes=1)).astimezone(settings.zone)
        db.execute(
            "INSERT INTO tasks (title, due_date, due_time, created_at) VALUES (?, ?, ?, ?)",
            ("Agora", f"{local:%Y-%m-%d}", f"{local:%H:%M}", "2020-01-01T00:00:00Z"),
        )
    deadline = time.monotonic() + 5
    while not any("Agora" in text for _, text in screen.shown) and time.monotonic() < deadline:
        time.sleep(0.02)
    loop.stop()
    assert any("Agora" in text for _, text in screen.shown)


def test_only_production_warns_by_itself(tmp_path: Path) -> None:
    assert not make_settings(tmp_path).use_notices
    assert make_settings(tmp_path, env=Environment.production).use_notices
    assert not make_settings(tmp_path, env=Environment.production, notices=False).use_notices


def test_evening_invites_to_close_the_day(world: World) -> None:
    world.do("07:00", "rotina", "salvar_habito", name="Leitura")
    world.do("07:00", "rotina", "salvar_modo", id=1, name="Normal", items=[{"habit_id": 1}])
    assert world.tick("21:30") == []  # nasce desligado
    world.do("07:00", "avisos", "configurar", evening_time="21:30")
    assert world.tick("21:29") == []
    assert world.tick("21:30") == [("Fechar o dia", "0 de 1 hábitos hoje. Falta registrar algum?")]
    assert world.tick("21:31") == []


def test_evening_is_silent_when_the_day_is_closed(world: World) -> None:
    world.do("07:00", "rotina", "salvar_habito", name="Leitura")
    world.do("07:00", "rotina", "salvar_modo", id=1, name="Normal", items=[{"habit_id": 1}])
    world.do("07:00", "avisos", "configurar", evening_time="21:30")
    world.do("20:00", "rotina", "registrar", habit="1")
    world.do("20:00", "revisao", "salvar_dia", text="Dia tranquilo")
    assert world.tick("21:30") == []


def test_sunday_review_invites_once_and_only_if_not_done(world: World) -> None:
    world.do("07:00", "avisos", "configurar", review_time="18:00")
    assert world.tick("18:00", day=21) == []  # sábado
    assert [title for title, _ in world.tick("18:00", day=22)] == ["Revisão da semana"]
    assert world.tick("19:00", day=22) == []
    world.do("10:00", "revisao", "salvar_semana", date="2026-11-17")
    assert world.tick("18:00", day=29)  # a semana seguinte tem a sua própria revisão


def test_settings_change_only_what_was_sent(world: World) -> None:
    world.do("07:00", "avisos", "configurar", summary_time="07:15")
    data = world.do("07:00", "avisos", "configurar", evening_time="22:00").data
    assert (data.summary_time, data.evening_time, data.review_time) == ("07:15", "22:00", None)
    data = world.do("07:00", "avisos", "configurar", evening_time=None).data
    assert (data.summary_time, data.evening_time) == ("07:15", None)


def test_event_warns_a_little_before(world: World) -> None:
    world.do("07:00", "agenda", "criar", title="Dentista", date="2026-11-17", start_time="15:00")
    world.do("07:00", "agenda", "criar", title="Feriado", date="2026-11-17")
    assert world.tick("14:44") == []
    assert world.tick("14:45") == [("Às 15:00", "15:00 Dentista")]
    assert world.tick("14:46") == []
    world.do("14:50", "agenda", "criar", title="Já passou", date="2026-11-17", start_time="14:00")
    assert world.tick("14:51") == []


def test_summary_starts_with_the_agenda(world: World) -> None:
    world.do("07:00", "agenda", "criar", title="Prova", date="2026-11-17", start_time="19:00")
    summary = world.do("08:00", "avisos", "resumo")
    assert [e.title for e in summary.data.events] == ["Prova"]
    assert "- 19:00 Prova" in summary.message


def test_event_at_midnight_warns_the_night_before(world: World) -> None:
    world.do("10:00", "agenda", "criar", title="Virada", date="2026-11-18", start_time="00:05")
    assert world.tick("23:49") == []
    assert world.tick("23:51") == [("Às 00:05", "00:05 Virada")]
    assert world.tick("00:01", day=18) == []


def test_choosing_an_hour_already_gone_does_not_warn(world: World) -> None:
    world.do("10:00", "tarefas", "add", title="Remédio", due_date="2026-11-17")
    world.do("16:00", "tarefas", "editar", id=1, due_time="15:00")
    assert world.tick("16:01") == []


def test_one_broken_notice_does_not_silence_the_others(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(ctx: Context) -> Any:
        raise RuntimeError("defeito")

    monkeypatch.setattr("jarvis.modules.notices.module.summary.build", broken)
    world.do("07:00", "avisos", "configurar", summary_time="08:00")
    world.do("07:00", "tarefas", "add", title="Ligar", due_time="09:00")
    assert world.tick("09:00") == [("Lembrete das 09:00", "Ligar")]


def test_summary_looks_ahead(world: World) -> None:
    world.do("07:00", "agenda", "criar", title="Prova de Cálculo", date="2026-11-20")
    world.do("07:00", "agenda", "criar", title="Prova final", date="2026-11-30")  # ainda longe
    world.do("07:00", "tarefas", "add", title="Entregar o projeto", due_date="2026-11-18")
    world.do("07:00", "planejamento", "nova_conta", name="Salário", amount=1400, day=25,
             kind="income")  # fmt: skip
    data = world.do("08:00", "avisos", "resumo")
    assert "Vem aí: Entregar o projeto amanhã, Prova de Cálculo em 3 dias." in data.message
    assert "Previsto: dá para gastar até R$ 100,00 por dia neste mês." in data.message
    world.do("07:00", "avisos", "configurar", summary_time="8h")
    [(_, text)] = world.tick("08:00")
    assert "Vem aí: Entregar o projeto amanhã." in text and "R$ 100,00 por dia" in text
