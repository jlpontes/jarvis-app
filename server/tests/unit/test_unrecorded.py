"""O que a pessoa conta fica registrado, ou ela fica sabendo que não ficou."""

import pytest

from jarvis.assistant.guards import unrecorded
from jarvis.assistant.service import ALREADY, NOT_NOTED, Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, Dispatch
from tests.unit.test_assistant import FakeModel, say, use
from tests.unit.test_dayplan import habit, ok, routine

HABITS = ["Estudo", "Academia"]


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings, dispatch: Dispatch) -> Context:
    ConversationStore.init(db)
    routine(dispatch, {"habit_id": habit(dispatch, "Estudo"), "target": 60})
    return Context.create(db, settings.zone, FIXED_NOW)


@pytest.mark.parametrize(
    "said",
    ["treinei hoje", "estudei 40 minutos", "gastei 30 no almoço", "anota: comprar pão"],
)
def test_a_report_answered_with_small_talk(said: str) -> None:
    assert unrecorded("Que bom! Continue assim.", said, HABITS)


@pytest.mark.parametrize(
    ("said", "reply"),
    [
        ("treinei hoje?", "Sim, às 7h."),
        ("não treinei hoje", "Tudo bem, amanhã tem mais."),
        ("vou estudar mais tarde", "Bom estudo!"),
        ("gastei demais", "Acontece."),
        ("gastei 300 num tênis ano passado", "Entendi."),
        ("treinei hoje", "Boa! Quanto tempo?"),
        ("treinei hoje", "Não achei esse hábito na sua rotina."),
        ("oi, tudo bem", "Olá!"),
    ],
)
def test_what_is_not_a_forgotten_record(said: str, reply: str) -> None:
    assert not unrecorded(reply, said, HABITS)


def test_reminded_once_the_model_records(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    order = use(("rotina_registrar", {"habit": "Estudo", "amount": 40}))
    model = FakeModel(say("Que bom!"), order, say("Registrei 40 minutos de Estudo."))
    turn = Assistant(registry, model).ask(ctx, "estudei 40 minutos")
    assert [a.ok for a in turn.actions] == [True]
    assert turn.reply == "Registrei 40 minutos de Estudo."


def test_a_model_that_insists_is_not_left_to_pretend(
    ctx: Context, registry: ModuleRegistry
) -> None:
    model = FakeModel(say("Que bom!"), say("Que bom!"))
    turn = Assistant(registry, model).ask(ctx, "estudei 40 minutos")
    assert turn.reply == f"Que bom! {NOT_NOTED}"


def test_the_same_message_again(ctx: Context, registry: ModuleRegistry, dispatch: Dispatch) -> None:
    order = use(("tarefas_add", {"title": "Comprar pão"}))
    model = FakeModel(order, say("Anotei."), say("Anotei."), say("Anotei."), say("Anotei."))
    jarvis = Assistant(registry, model)
    jarvis.ask(ctx, "anota: comprar pão")
    assert jarvis.ask(ctx, "Anota:  comprar pão").reply == ALREADY
    assert len(ok(dispatch, "tarefas", "listar").data) == 1
    # Duas repetições depois, a mensagem anterior já não é a que registrou.
    assert "nada mudou" in jarvis.ask(ctx, "anota: comprar pão").reply


def test_the_total_of_so_much_each_is_already_calculated(
    ctx: Context, registry: ModuleRegistry
) -> None:
    model = FakeModel(say("Quer que eu registre?"))
    Assistant(registry, model).ask(ctx, "comprei 2 livros de 40 cada")
    assert "R$ 80,00. É um lançamento só" in str(model.requests[0][-1]["content"])
