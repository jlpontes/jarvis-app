"""O que aparece enquanto o Jarvis responde, e como ele para no meio."""

import socket
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.assistant.llm import Message, ModelReply, OllamaModel, Tool, ToolCall
from jarvis.assistant.progress import Progress, Stop, Stopped
from jarvis.assistant.service import STOPPED, STOPPED_AFTER, STOPPED_WAITING, Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.assistant.tools import SOURCES, tool_map
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, TEST_PASSWORD, Dispatch

type Round = Callable[[], ModelReply]


class Script:
    """Uma IA falsa em que cada rodada roda um pedaço do teste antes de responder."""

    def __init__(self, *rounds: Round) -> None:
        self.rounds = list(rounds)
        self.requests: list[list[Message]] = []

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        self.requests.append(messages)
        return self.rounds.pop(0)()

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        raise NotImplementedError


def use(*calls: tuple[str, dict[str, Any]]) -> ModelReply:
    return ModelReply("", [ToolCall(name, args) for name, args in calls])


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


def test_each_step_shows_up_before_the_answer(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Pagar a luz")
    seen: list[list[str]] = []

    def look() -> None:
        [working] = jarvis.working()
        assert working.text == "anota pão, vê as tarefas e apaga a de pagar a luz"
        seen.append([step.text for step in working.steps])

    def first() -> ModelReply:
        look()
        return use(("tarefas_add", {"title": "pão"}), ("tarefas_listar", {}))

    def second() -> ModelReply:
        look()
        return use(("tarefas_remover", {"id": 1}))

    def third() -> ModelReply:
        look()
        assert [s.waiting for s in jarvis.working()[0].steps] == [False, False, True]
        return ModelReply("Anotei o pão. Confirma apagar a outra?")

    jarvis = Assistant(registry, Script(first, second, third))
    turn = jarvis.ask(ctx, "anota pão, vê as tarefas e apaga a de pagar a luz")
    assert jarvis.working() == []
    assert seen[0] == []
    assert seen[1] == [turn.actions[0].message, "Olhei as tarefas"]
    assert seen[2] == [*seen[1], "Apaga uma tarefa: espera o seu ok"]
    assert [a.source for a in turn.actions] == ["", "as tarefas"]


def test_stopping_before_anything_changes_nothing(ctx: Context, registry: ModuleRegistry) -> None:
    def first() -> ModelReply:
        assert jarvis.stop(jarvis.working()[0].turn_id)
        assert jarvis.working()[0].stopping
        return use(("tarefas_add", {"title": "pão"}))

    jarvis = Assistant(registry, Script(first))
    turn = jarvis.ask(ctx, "anota pão")
    assert (turn.reply, turn.actions) == (STOPPED, [])
    assert not jarvis.stop(turn.id)  # já acabou


def test_stopping_halfway_keeps_what_was_done_and_its_undo(
    ctx: Context, registry: ModuleRegistry
) -> None:
    def second() -> ModelReply:
        jarvis.stop(jarvis.working()[0].turn_id)
        return use(("tarefas_add", {"title": "leite"}))

    script = Script(
        lambda: use(("tarefas_add", {"title": "pão"})), second, lambda: ModelReply("Às ordens.")
    )
    jarvis = Assistant(registry, script)
    turn = jarvis.ask(ctx, "anota pão e leite")
    assert turn.reply == STOPPED_AFTER and len(turn.actions) == 1
    assert "Desfeito" in jarvis.undo(ctx, turn.id, 0)[0]
    # Na pergunta seguinte, a IA sabe que o leite ficou de fora.
    jarvis.ask(ctx, "oi")
    assert any("pediu para parar" in str(m["content"]) for m in script.requests[-1])


def test_stopping_with_a_card_open_leaves_the_card(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Pagar a luz")

    def second() -> ModelReply:
        jarvis.stop(jarvis.working()[0].turn_id)
        return ModelReply("", [ToolCall("tarefas_listar", {})])

    jarvis = Assistant(registry, Script(lambda: use(("tarefas_remover", {"id": 1})), second))
    turn = jarvis.ask(ctx, "apaga a tarefa de pagar a luz")
    assert turn.reply == STOPPED_WAITING and turn.proposals[0].status == "pending"


def test_an_answer_that_arrives_first_wins(ctx: Context, registry: ModuleRegistry) -> None:
    def only() -> ModelReply:
        jarvis.stop(jarvis.working()[0].turn_id)
        return ModelReply("Bom dia!")

    jarvis = Assistant(registry, Script(only))
    assert jarvis.ask(ctx, "oi").reply == "Bom dia!"


def test_stopping_does_not_wait_for_the_model() -> None:
    """A IA pode levar um minuto: parar desliga na hora, e o Ollama percebe."""
    noticed = threading.Event()
    with socket.create_server(("127.0.0.1", 0)) as server:

        def slow() -> None:
            line, _ = server.accept()
            with line:
                while line.recv(65536):  # recebe o pedido e nunca responde
                    pass
            noticed.set()

        threading.Thread(target=slow, daemon=True).start()
        model = OllamaModel(f"http://127.0.0.1:{server.getsockname()[1]}", "m", timeout=30)
        progress = Progress(1, "oi")
        threading.Timer(0.2, progress.stop.ask).start()
        started = time.monotonic()
        with pytest.raises(Stopped):
            model.chat([], [], progress.stop)
        assert time.monotonic() - started < 5
        assert noticed.wait(5)
        with pytest.raises(Stopped):  # pedido antes mesmo de começar
            model.chat([], [], progress.stop)


def test_every_lookup_says_where_it_looked(registry: ModuleRegistry) -> None:
    reads = {f"{module}.{i.name}" for module, i in tool_map(registry).values() if i.reads}
    assert reads - SOURCES.keys() == set()


def test_api_shows_and_stops_an_answer(settings: Settings) -> None:
    waiting, go = threading.Event(), threading.Event()

    def first() -> ModelReply:
        waiting.set()
        assert go.wait(10)
        return use(("tarefas_add", {"title": "pão"}))

    with TestClient(create_app(settings, model=Script(first))) as client:
        assert client.get("/api/assistant/working").status_code == 401
        assert client.post("/api/assistant/stop", json={"turn_id": 1}).status_code == 401
        client.post("/api/login", json={"password": TEST_PASSWORD})
        answers: list[dict[str, Any]] = []

        def ask() -> None:
            answers.append(client.post("/api/assistant", json={"text": "anota pão"}).json())

        asking = threading.Thread(target=ask)
        asking.start()
        assert waiting.wait(10)
        [working] = client.get("/api/assistant/working").json()["data"]
        assert (working["text"], working["steps"], working["stopping"]) == ("anota pão", [], False)
        stopped = client.post("/api/assistant/stop", json={"turn_id": working["turn_id"]})
        assert stopped.json()["message"] == "Parando."
        go.set()
        asking.join(10)
        assert answers[0]["data"]["reply"] == STOPPED
        assert client.get("/api/assistant/working").json()["data"] == []
        again = client.post("/api/assistant/stop", json={"turn_id": working["turn_id"]})
        assert again.json()["message"] == "Já tinha terminado."
