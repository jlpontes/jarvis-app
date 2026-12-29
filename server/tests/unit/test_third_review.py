"""Os casos difíceis da terceira revisão: cada um já falhou de verdade um dia."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from jarvis.assistant.guards import mistake_in
from jarvis.assistant.llm import Message, ModelReply, Tool, ToolCall
from jarvis.assistant.progress import Stop
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.agenda.models import CreateArgs
from jarvis.modules.focus.module import FocusModule
from tests.conftest import Dispatch

type Run = Callable[..., Any]


def at(text: str) -> datetime:
    return datetime.fromisoformat(f"{text}:00-03:00").astimezone(UTC)


NOW = at("2026-12-22T14:00")  # terça
TZ = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def ok(dispatch: Dispatch) -> Run:
    def run(module: str, action: str, *, now: datetime = NOW, **args: Any) -> Any:
        response = dispatch(module, action, now=now, **args)
        assert response.ok, response.message
        return response

    return run


# --- Memória


@pytest.mark.parametrize(
    "text",
    [
        "A senha do gov.br é 12345abc",
        "Minha senha do banco 998877",
        "senha do cofre 4412",
        "O PIN do cartão 4455",
        "A senha do Sr. Carlos é batata9",
        "Meu cartão é 4111.1111.1111.1111",
    ],
)
def test_a_secret_is_never_kept(dispatch: Dispatch, text: str) -> None:
    assert not dispatch("memoria", "guardar", text=text).ok


@pytest.mark.parametrize(
    "text",
    [
        "A senha do wifi fica no caderno",
        "A senha do wifi está no caderno que é azul",
        "A senha do wifi está no caderno, que é azul",
        "A senha do wifi fica no caderno: gaveta de cima",
        "Esqueço sempre a senha do banco, então é bom ligar antes",
        "Troco a senha do trabalho todo mês, o prazo é dia 10",
        "Troquei a senha do banco em 2026",
    ],
)
def test_talking_about_a_secret_is_fine(dispatch: Dispatch, text: str) -> None:
    assert dispatch("memoria", "guardar", text=text).ok


def test_grandma_and_grandpa_are_two_facts(ok: Run) -> None:
    ok("memoria", "guardar", text="Avó: Ana, 12 de março")
    ok("memoria", "guardar", text="Avô: Ana, 12 de março")
    assert len(ok("memoria", "listar").data) == 2


# --- Foco


def _routine(ok: Run) -> None:
    ok("rotina", "salvar_habito", name="Estudo", unit="minutes")
    for i, n in ((1, "Normal"), (2, "Aula")):
        t = 60 if i == 1 else 30
        ok(
            "rotina",
            "salvar_modo",
            id=i,
            name=n,
            items=[{"habit_id": 1, "target": t, "min_target": 20}],
        )


def _notices(
    registry: ModuleRegistry, db: Database, settings: Settings, now: datetime
) -> list[str]:
    module = registry.get("foco")
    assert isinstance(module, FocusModule)
    return [t for _, _, t in module.notices(Context.create(db, settings.zone, now))]


def test_the_notice_does_not_promise_what_was_not_written(
    ok: Run, registry: ModuleRegistry, db: Database, settings: Settings
) -> None:
    _routine(ok)
    ok("foco", "comecar", habit="Estudo", minutes=25)
    ok("rotina", "arquivar_habito", id=1, now=at("2026-12-22T14:10"))
    (text,) = _notices(registry, db, settings, at("2026-12-22T14:26"))
    assert "Já anotei" not in text


def test_discarding_late_writes_nothing_or_says_what_was_written(
    ok: Run, dispatch: Dispatch
) -> None:
    _routine(ok)
    ok("foco", "comecar", habit="Estudo", minutes=25)
    ok("foco", "descartar", now=at("2026-12-22T14:26"))
    assert ok("rotina", "dia").data.items[0].amount == 0

    ok("foco", "comecar", habit="Estudo", minutes=25)
    ok("foco", "agora", now=at("2026-12-22T14:26"))  # o relógio chegou antes do toque
    late = dispatch("foco", "descartar", now=at("2026-12-22T14:26"))
    assert (late.ok, "25 min anotados" in late.message) == (False, True)


def test_minutes_never_become_pages(ok: Run, dispatch: Dispatch) -> None:
    ok("rotina", "salvar_habito", name="Inglês", unit="minutes")
    ok("foco", "comecar", habit="Inglês", minutes=25)
    dispatch("rotina", "salvar_habito", id=1, name="Inglês", unit="pages")
    ok("foco", "terminar", now=at("2026-12-22T14:20"))
    items = ok("rotina", "dia").data.items
    assert not any(i.unit == "pages" and i.amount for i in items)


def test_the_plan_waits_for_the_focus(ok: Run) -> None:
    _routine(ok)
    ok("foco", "comecar", habit="Estudo", minutes=50)
    slots = ok("plano", "dia", now=at("2026-12-22T14:05")).data.slots
    assert [(s.start, s.end, s.title, s.note) for s in slots] == [
        ("14:00", "14:50", "Estudo", "em foco"),
    ]


# --- Agenda


def test_search_skips_the_cancelled_week(ok: Run) -> None:
    ok("agenda", "criar", title="Cálculo", date="2026-12-22", start_time="19:00", weekly=True)
    ok("agenda", "pular", id=1, date="2026-12-22")
    (event,) = ok("agenda", "ver", text="cálculo").data.events
    assert event.date == date(2026, 12, 29) or event.skipped


def test_a_birthday_may_carry_the_birth_year() -> None:
    args = CreateArgs(title="Aniversário da mãe", date=date(1960, 3, 12), yearly=True)
    assert mistake_in(args, NOW.astimezone(TZ)) is None


@pytest.mark.parametrize("who", ["do meu pai", "da minha mãe", "do meu irmão"])
def test_a_gift_for_the_family(ok: Run, who: str) -> None:
    ok("agenda", "criar", title=f"Aniversário {who}", date="2026-12-29", yearly=True)
    keys = [o.key for o in ok("sugestoes", "listar").data]
    assert any(k.startswith("gift:") for k in keys)


def test_no_gift_for_myself(ok: Run) -> None:
    ok("agenda", "criar", title="Meu aniversário", date="2026-12-29", yearly=True)
    assert not any(o.key.startswith("gift:") for o in ok("sugestoes", "listar").data)


@pytest.mark.parametrize(
    "title",
    [
        "Comprar capa à prova d'água",
        "Fone à prova de suor",
        "Provar o vestido",
        "Prova do vestido de noiva",
        "Prova de ciclismo",
        "Renovar certificação digital",
    ],
)
def test_not_every_prova_is_an_exam(ok: Run, title: str) -> None:
    ok("tarefas", "add", title=title, due_date="2026-12-29")
    assert not any(o.key.startswith("study:") for o in ok("sugestoes", "listar").data)


def test_exam_in_two_places_is_one(ok: Run) -> None:
    ok("agenda", "criar", title="Prova de Cálculo", date="2026-12-28", start_time="19:00")
    ok("tarefas", "add", title="Prova de cálculo", due_date="2026-12-28")
    assert len(ok("avisos", "resumo").data.coming) == 1


def test_a_habit_whose_time_passed_finds_a_new_one(ok: Run) -> None:
    ok("rotina", "salvar_habito", name="Treino", unit="check")
    ok(
        "rotina",
        "salvar_modo",
        id=1,
        name="Normal",
        items=[{"habit_id": 1, "start_time": "09:00", "end_time": "10:00"}],
    )
    data = ok("plano", "dia").data
    assert "Treino" in [s.title for s in data.slots] + data.left


def test_nothing_is_planned_after_bedtime(ok: Run) -> None:
    ok(
        "rotina",
        "salvar_modo",
        id=1,
        name="Normal",
        items=[{"title": "Dormir", "start_time": "21:00"}],
    )
    ok("tarefas", "add", title="Lavar louça", due_date="2026-12-22")
    slots = ok("plano", "dia", now=at("2026-12-22T20:50")).data.slots
    assert not [s for s in slots if s.proposed and s.start >= "21:00"]


# --- Aprovação tardia


class _Model:
    def __init__(self, tool: str, args: dict[str, Any]) -> None:
        self._replies = [ModelReply("", [ToolCall(tool, args)]), ModelReply("Confira o cartão.")]

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        return self._replies.pop(0)

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        raise NotImplementedError


def _late(
    registry: ModuleRegistry,
    db: Database,
    settings: Settings,
    say: str,
    tool: str,
    args: dict[str, Any],
    asked: str,
    approved: str,
    between: Callable[[], object],
) -> Any:
    ConversationStore.init(db)
    a = Assistant(registry, _Model(tool, args))
    turn = a.ask(Context.create(db, settings.zone, at(asked)), say)
    between()
    return a.decide(
        Context.create(db, settings.zone, at(approved)), turn.proposals[0].id, approve=True
    )


def test_a_change_approved_after_midnight_updates_the_goal(
    ok: Run, registry: ModuleRegistry, db: Database, settings: Settings
) -> None:
    _routine(ok)
    ok("agenda", "criar", title="Cálculo", date="2026-12-23", start_time="19:00")
    ok("rotina", "ligar_agenda", title="Cálculo", mode_id=2)
    morning = at("2026-12-23T08:00")
    _late(
        registry,
        db,
        settings,
        "cancela o cálculo de amanhã",
        "agenda_remover",
        {"id": 1},
        "2026-12-22T23:50",
        "2026-12-23T09:00",
        lambda: ok("rotina", "registrar", habit="Estudo", amount=30, now=morning),
    )
    item = ok("rotina", "dia", now=at("2026-12-23T09:01")).data.items[0]
    assert (item.target, item.level) == (60, "kept")


def test_the_habit_on_the_card_is_the_one_changed(
    ok: Run, registry: ModuleRegistry, db: Database, settings: Settings
) -> None:
    ok("rotina", "salvar_habito", name="Estudo de inglês", unit="minutes")
    ok("rotina", "registrar", habit="Estudo de inglês", amount=40)

    def meanwhile() -> None:
        ok("rotina", "salvar_habito", name="Estudo", unit="minutes")
        ok("rotina", "registrar", habit="Estudo", amount=50)

    _late(
        registry,
        db,
        settings,
        "zera o estudo",
        "rotina_corrigir",
        {"habit": "estudo", "amount": 0},
        "2026-12-22T14:00",
        "2026-12-22T14:30",
        meanwhile,
    )
    got = {i.title: i.amount for i in ok("rotina", "dia").data.items}
    assert got == {"Estudo": 50}


def test_two_taps_recall_once(ok: Run) -> None:
    ok("aprendizado", "anotar", title="SQL")
    day = at("2026-12-24T10:00")
    first = ok("aprendizado", "relembrei", id=1, remembered=True, now=day).data.next_recall
    assert ok("aprendizado", "relembrei", id=1, remembered=True, now=day).data.next_recall == first


# --- Fechar o dia


def test_closing_the_day_after_midnight(ok: Run) -> None:
    """A tela aberta às 23:59 do dia 22 envia às 00:00 do dia 23."""
    late = at("2026-12-23T00:00")
    ok("rotina", "salvar_habito", name="Treino", unit="check")
    ok("rotina", "salvar_modo", id=1, name="Normal", items=[{"habit_id": 1}])
    ok("revisao", "fechar_dia", now=late, date="2026-12-22", text="Bom dia", habits=[1])
    amounts = [
        ok("rotina", "dia", date=d).data.items[0].amount for d in ("2026-12-22", "2026-12-23")
    ]
    assert amounts == [1, 0]
    assert ok("revisao", "hoje", now=late).data.note is None
