"""O assistente com uma IA falsa: respostas combinadas, nenhuma chamada de verdade."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.assistant.guards import amounts_in, plain_answer
from jarvis.assistant.llm import Message, ModelReply, Tool, ToolCall
from jarvis.assistant.models import ProposalStatus
from jarvis.assistant.prompt import system_prompt
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.assistant.tools import tool_map, tool_schema
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, TEST_PASSWORD, Dispatch


class FakeModel:
    """Devolve as respostas combinadas, na ordem, e guarda o que recebeu."""

    def __init__(self, *replies: ModelReply | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[list[Message]] = []
        self.tools: list[Tool] = []

    def chat(self, messages: list[Message], tools: list[Tool]) -> ModelReply:
        self.requests.append(messages)
        self.tools = tools
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def say(text: str) -> ModelReply:
    return ModelReply(text)


def use(*calls: tuple[str, dict[str, Any]]) -> ModelReply:
    return ModelReply("", [ToolCall(name, args) for name, args in calls])


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


def assistant(registry: ModuleRegistry, *replies: ModelReply | Exception) -> Assistant:
    return Assistant(registry, FakeModel(*replies), "Ana")


def test_plain_conversation(ctx: Context, registry: ModuleRegistry) -> None:
    turn = assistant(registry, say("Olá!")).ask(ctx, "oi")
    assert (turn.reply, turn.actions, turn.proposals) == ("Olá!", [], [])


def test_creates_directly_and_reports_what_really_happened(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    jarvis = assistant(
        registry,
        use(("tarefas_add", {"title": "Pagar a luz", "due_date": "2026-11-20"})),
        say("Anotado."),
    )
    turn = jarvis.ask(ctx, "me lembra de pagar a luz sexta")
    assert turn.reply == "Anotado."
    assert [(a.action, a.ok) for a in turn.actions] == [("add", True)]
    listed = dispatch("tarefas", "listar").data
    assert listed is not None and listed[0].title == "Pagar a luz"


@pytest.mark.parametrize("approve", [True, False])
def test_removing_waits_for_the_ok(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, approve: bool
) -> None:
    dispatch("tarefas", "add", title="Comprar pão")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Espero seu ok."))
    turn = jarvis.ask(ctx, "apaga a tarefa do pão")

    assert turn.actions == [] and len(turn.proposals) == 1
    proposal = turn.proposals[0]
    assert proposal.status is ProposalStatus.pending
    assert proposal.target is not None and "Comprar pão" in proposal.target
    assert len(dispatch("tarefas", "listar").data or []) == 1  # nada mudou ainda

    decided = jarvis.decide(ctx, proposal.id, approve).proposals[0]
    assert decided.status is (ProposalStatus.done if approve else ProposalStatus.rejected)
    assert len(dispatch("tarefas", "listar").data or []) == (0 if approve else 1)
    with pytest.raises(JarvisError):  # o segundo toque não executa de novo
        jarvis.decide(ctx, proposal.id, True)


def test_editing_shows_what_will_change(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Dentista", due_date="2026-11-18")
    jarvis = assistant(
        registry,
        use(("tarefas_editar", {"id": 1, "due_date": "remover", "priority": "alta", "title": ""})),
        say("Ok?"),
    )
    proposal = jarvis.ask(ctx, "tira o prazo do dentista e põe alta").proposals[0]
    # title="" é "não falei": não vira mudança.
    assert proposal.changes == ["Prazo: nenhum", "Prioridade: alta"]
    jarvis.decide(ctx, proposal.id, True)
    listed: Any = dispatch("tarefas", "listar").data
    task = listed[0]
    assert (task.title, task.due_date, task.priority) == ("Dentista", None, "high")


def test_unknown_target_goes_back_to_the_model(ctx: Context, registry: ModuleRegistry) -> None:
    model = FakeModel(use(("tarefas_remover", {"id": 9})), say("Não achei essa."))
    turn = Assistant(registry, model).ask(ctx, "apaga a 9")
    assert turn.proposals == []
    assert "não encontrada" in model.requests[1][-1]["content"]


def test_amount_that_nobody_said_becomes_a_proposal(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    jarvis = assistant(
        registry,
        use(
            ("financas_add", {"description": "almoço", "amount": 32.5}),
            ("financas_add", {"description": "uber", "amount": 99}),
        ),
        say("Um registrado, outro espera."),
    )
    turn = jarvis.ask(ctx, "gastei 32,50 no almoço e uns trocados de uber")
    assert [a.message for a in turn.actions if "almoço" in a.message]
    assert len(turn.actions) == 1 and len(turn.proposals) == 1
    assert "Valor: R$ 99,00" in turn.proposals[0].changes
    assert len(dispatch("financas", "listar").data or []) == 1


def test_repeated_calls_run_once(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    call = use(("tarefas_add", {"title": "x"}))
    assistant(registry, call, call, call, say("feito")).ask(ctx, "anota x")
    assert len(dispatch("tarefas", "listar").data or []) == 1


def test_endless_loop_is_cut(ctx: Context, registry: ModuleRegistry) -> None:
    calls = [use(("tarefas_add", {"title": f"t{i}"})) for i in range(20)]
    turn = assistant(registry, *calls).ask(ctx, "x")
    assert turn.reply == "Pronto." and len(turn.actions) == 6


def test_bad_calls_are_explained_to_the_model(ctx: Context, registry: ModuleRegistry) -> None:
    model = FakeModel(
        use(("nao_existe", {}), ("tarefas_add", {}), ("tarefas_add", {"title": "x", "cor": 1})),
        say("Desculpe."),
    )
    turn = Assistant(registry, model).ask(ctx, "x")
    contents = [m["content"] for m in model.requests[1] if m["role"] == "tool"]
    assert len(contents) == 3 and all(c.startswith("Erro:") for c in contents)
    assert turn.actions == [] and turn.proposals == []


def test_failure_before_doing_anything_leaves_no_trace(
    ctx: Context, registry: ModuleRegistry
) -> None:
    jarvis = assistant(registry, JarvisError("IA desligada"))
    with pytest.raises(JarvisError, match="desligada"):
        jarvis.ask(ctx, "oi")
    assert jarvis.history(ctx) == []


def test_failure_after_an_action_still_tells_what_was_done(
    ctx: Context, registry: ModuleRegistry
) -> None:
    jarvis = assistant(registry, use(("tarefas_add", {"title": "x"})), JarvisError("Caiu."))
    turn = jarvis.ask(ctx, "anota x")
    assert len(turn.actions) == 1 and "Caiu." in turn.reply


def test_model_remembers_and_knows_what_happened_to_proposals(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="pão")
    model = FakeModel(use(("tarefas_feito", {"id": 1})), say("Espero o ok."), say("De nada."))
    jarvis = Assistant(registry, model)
    jarvis.decide(ctx, jarvis.ask(ctx, "terminei o pão").proposals[0].id, True)
    jarvis.ask(ctx, "valeu")
    replay = model.requests[-1]
    assert [m["role"] for m in replay] == [
        "system", "user", "assistant", "tool", "assistant", "user",
    ]  # fmt: skip
    assert "aprovou" in replay[3]["content"]
    assert all("proposal_id" not in m for m in replay)


@pytest.mark.parametrize(("answer", "left"), [("Sim!", 0), ("não", 1)])
def test_plain_yes_or_no_answers_the_single_card(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, answer: str, left: int
) -> None:
    dispatch("tarefas", "add", title="pão")
    # Só duas respostas da IA: o "sim" não pode chegar até ela.
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Ok?"))
    jarvis.ask(ctx, "apaga o pão")
    jarvis.ask(ctx, answer)
    assert len(dispatch("tarefas", "listar").data or []) == left


def test_yes_with_two_cards_is_not_guessed(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    for title in ("a", "b"):
        dispatch("tarefas", "add", title=title)
    jarvis = assistant(
        registry,
        use(("tarefas_remover", {"id": 1}), ("tarefas_remover", {"id": 2})),
        say("Ok?"),
        say("Escolha nos cartões."),
    )
    jarvis.ask(ctx, "apaga tudo")
    jarvis.ask(ctx, "sim")
    assert len(dispatch("tarefas", "listar").data or []) == 2


def test_old_proposals_expire(ctx: Context, registry: ModuleRegistry, dispatch: Dispatch) -> None:
    dispatch("tarefas", "add", title="pão")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Ok?"))
    proposal = jarvis.ask(ctx, "apaga").proposals[0]
    later = Context.create(ctx.db, ctx.tz, FIXED_NOW + timedelta(hours=25))
    with pytest.raises(JarvisError):
        jarvis.decide(later, proposal.id, True)
    assert jarvis.history(later)[0].proposals[0].status is ProposalStatus.expired


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Sim", True),
        ("ok!", True),
        ("pode, sim", True),
        ("Não", False),
        ("deixa pra lá", False),
        ("sim, mas muda a data", None),
        ("não sei", None),
        ("", None),
    ],
)
def test_plain_answer(text: str, answer: bool | None) -> None:
    assert plain_answer(text) is answer


def test_amounts_in_text() -> None:
    text = "gastei R$ 1.234,56, 3 mil de aluguel, 20k no carro e 15."
    assert {int(a * 100) for a in amounts_in(text)} == {123456, 300000, 2000000, 1500}


def test_prompt_uses_the_local_day() -> None:
    from zoneinfo import ZoneInfo

    late = datetime(2026, 11, 18, 1, 0, tzinfo=UTC)  # ainda dia 17 em São Paulo
    prompt = system_prompt(late, ZoneInfo("America/Sao_Paulo"), "Ana")
    assert "terça-feira (hoje): 2026-11-17" in prompt and "de Ana" in prompt


def test_tools_are_simple_and_skip_unavailable_modules(registry: ModuleRegistry) -> None:
    tools = tool_map(registry)
    assert "tarefas_add" in tools and not any(name.startswith("mac_") for name in tools)
    schema = tool_schema("tarefas_add", tools["tarefas_add"][1])
    parameters = schema["function"]["parameters"]
    assert parameters["required"] == ["title"]
    assert parameters["properties"]["priority"]["enum"] == ["low", "medium", "high"]
    assert "$ref" not in str(schema) and "anyOf" not in str(schema)


# --- Pela API ---


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    model = FakeModel(
        use(("tarefas_add", {"title": "pão"})), say("Anotado."), JarvisError("IA desligada")
    )
    with TestClient(create_app(settings, model=model)) as client:
        client.post("/api/login", json={"password": TEST_PASSWORD})
        yield client


def test_api_conversation(client: TestClient) -> None:
    asked = client.post("/api/assistant", json={"text": "anota pão"}).json()
    assert asked["ok"] and asked["data"]["reply"] == "Anotado."
    state = client.get("/api/assistant").json()["data"]
    assert state["enabled"] and [t["user_text"] for t in state["turns"]] == ["anota pão"]
    failed = client.post("/api/assistant", json={"text": "oi"})
    assert failed.status_code == 400 and failed.json()["message"] == "IA desligada"
    assert client.post("/api/assistant", json={"text": "  "}).status_code == 400
    missing = client.post("/api/assistant/decide", json={"proposal_id": 9, "approve": True})
    assert missing.status_code == 400
    assert client.post("/api/assistant/clear").json()["ok"]
    assert client.get("/api/assistant").json()["data"]["turns"] == []


def test_api_needs_login(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/assistant").status_code == 401
        for path in ("", "/decide", "/clear"):
            assert client.post(f"/api/assistant{path}", json={}).status_code == 401


def test_api_without_model_is_off(settings: Settings, tmp_path: Path) -> None:
    with TestClient(create_app(settings)) as client:
        client.post("/api/login", json={"password": TEST_PASSWORD})
        assert client.get("/api/assistant").json()["data"]["enabled"] is False
        assert client.post("/api/assistant", json={"text": "oi"}).status_code == 400
