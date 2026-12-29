"""A fundação da 2.0: registro de atividades, respostas que sobrevivem a uma parada, sessões que
se encerram de verdade e um teto para o que chega. Tudo inventado."""

import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.api.auth import COOKIE_NAME, SessionSigner
from jarvis.api.limits import SMALL
from jarvis.assistant.llm import ModelReply, ToolCall
from jarvis.assistant.models import ProposalStatus
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import INTERRUPTED, UNSURE, ConversationStore
from jarvis.core import activity
from jarvis.core.activity import KEPT, Source
from jarvis.core.command import Command
from jarvis.core.config import Environment, Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, TEST_PASSWORD, TEST_SECRET_KEY, TEST_TOKEN, make_settings
from tests.unit.test_health import STRONG


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        yield client


@pytest.fixture
def ctx(db: Database, settings: Settings) -> Context:
    return Context.create(db, settings.zone, FIXED_NOW)


def enter(client: TestClient) -> str:
    assert client.post("/api/login", json={"password": TEST_PASSWORD}).status_code == 200
    return client.cookies[COOKIE_NAME]


def run(registry: ModuleRegistry, ctx: Context, module: str, action: str, **args: Any) -> Any:
    response = registry.dispatch(Command(module=module, action=action, args=args), ctx)
    assert response.ok, response.message
    return response.data


# --- Registro de atividades ---


def test_changes_are_recorded_and_reads_are_not(registry: ModuleRegistry, ctx: Context) -> None:
    run(registry, ctx, "tarefas", "add", title="Comprar pão")
    run(registry, ctx, "tarefas", "listar")
    assert not registry.dispatch(Command(module="tarefas", action="feito", args={"id": 99}), ctx).ok
    run(
        registry,
        replace(ctx, source=Source.terminal),
        "financas",
        "add",
        description="Café",
        amount="10",
        kind="expense",
    )
    found = run(registry, ctx, "atividade", "listar")
    assert [(a.module, a.source.value) for a in found] == [
        ("financas", "terminal"),
        ("tarefas", "screen"),
    ]
    assert "Comprar pão" in found[1].summary
    assert run(registry, ctx, "atividade", "listar", before=found[0].id)[0].module == "tarefas"
    assert len(run(registry, ctx, "atividade", "listar", source="terminal")) == 1


def test_intimate_text_stays_out(registry: ModuleRegistry, ctx: Context) -> None:
    fact = run(registry, ctx, "memoria", "guardar", text="Calço 42")
    run(registry, ctx, "memoria", "esquecer", id=fact.id)
    run(registry, ctx, "revisao", "anotar", text="Dia puxado")
    found = run(registry, ctx, "atividade", "listar")
    assert [a.summary for a in found][1:] == ["Algo esquecido.", "Algo novo na memória."]
    assert not [a for a in found if "42" in a.summary or "puxado" in a.summary]


def test_an_action_that_calls_others_is_one_line(registry: ModuleRegistry, ctx: Context) -> None:
    run(registry, ctx, "foco", "comecar", minutes=25)
    assert len(run(registry, ctx, "atividade", "listar")) == 1


def test_a_year_is_kept(db: Database, registry: ModuleRegistry, ctx: Context) -> None:
    for days, text in ((KEPT.days + 1, "velho"), (1, "novo")):
        when = ctx.now - KEPT * (days / KEPT.days)
        activity.record(db, when, Source.auto, "x", "y", text)
    activity.init(db, ctx.now)
    assert [a.summary for a in activity.latest(db, 10)] == ["novo"]


def test_a_broken_log_does_not_undo_the_action(
    db: Database, registry: ModuleRegistry, ctx: Context
) -> None:
    db.execute("DROP TABLE activity_log")
    assert run(registry, ctx, "tarefas", "add", title="Pão").title == "Pão"


# --- A conversa que para no meio ---


class Scripted:
    """Uma IA de mentira: cada resposta é uma chamada, um texto ou um erro."""

    def __init__(self, *steps: ModelReply | BaseException) -> None:
        self._steps = list(steps)

    def chat(self, messages: Any, tools: Any, stop: Any = None) -> ModelReply:
        step = self._steps.pop(0)
        if isinstance(step, BaseException):
            raise step
        return step

    def look(self, prompt: str, image: str, schema: Any, limit: int = 400) -> dict[str, Any]:
        raise NotImplementedError


ADD = ModelReply(
    text="", tool_calls=[ToolCall(name="tarefas_add", arguments={"title": "Comprar pão"})]
)


def test_an_unexpected_error_does_not_hide_what_was_done(
    registry: ModuleRegistry, ctx: Context, db: Database
) -> None:
    ConversationStore.init(db)
    turn = Assistant(registry, Scripted(ADD, RuntimeError("quebrou"))).ask(ctx, "comprar pão")
    assert "parei no meio" in turn.reply
    assert [a.action for a in turn.actions] == ["add"]
    assert run(registry, ctx, "atividade", "listar")[0].source is Source.chat


def test_a_stop_in_the_middle_is_told_at_the_next_start(
    registry: ModuleRegistry, ctx: Context, db: Database
) -> None:
    ConversationStore.init(db)
    store = ConversationStore(db)
    with pytest.raises(KeyboardInterrupt):  # o computador desligou depois da primeira ação
        Assistant(registry, Scripted(ADD, KeyboardInterrupt())).ask(ctx, "comprar pão")
    store.start_turn("oi", ctx.now)  # parou antes de fazer qualquer coisa
    assert store.recent(10) == []
    store.recover()
    turns = store.recent(10)
    assert [t.reply for t in turns] == [INTERRUPTED]
    assert turns[0].actions[0].undo is not None  # o Desfazer continua valendo


def test_an_approved_action_without_a_result_is_not_called_done(
    ctx: Context, registry: ModuleRegistry, db: Database
) -> None:
    ConversationStore.init(db)
    store = ConversationStore(db)
    turn = store.start_turn("apaga", ctx.now)
    cmd = Command(module="tarefas", action="remover", args={"id": 1})
    proposal = store.propose(turn, cmd, "Apagar", None, [], ctx.now)
    store.claim(proposal, ProposalStatus.done, ctx.now)
    store.recover()
    found = store.proposal(proposal)
    assert found is not None
    assert (found[0].status.value, found[0].result) == ("failed", UNSURE)


# --- Sessões ---


def test_leaving_ends_the_copied_cookie(client: TestClient) -> None:
    cookie = enter(client)
    assert client.post("/api/logout").status_code == 200
    client.cookies.set(COOKIE_NAME, cookie)
    assert client.get("/api/me").status_code == 401
    client.cookies.clear()
    enter(client)  # no mesmo segundo, a sessão nova vale
    assert client.get("/api/me").status_code == 200


def test_leaving_everywhere_survives_a_restart(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        phone = enter(client)
        client.cookies.clear()
        assert client.post("/api/logout/all").status_code == 401
        enter(client)
        assert client.post("/api/logout/all").status_code == 200
    with TestClient(create_app(settings)) as client:
        client.cookies.set(COOKIE_NAME, phone)
        assert client.get("/api/me").status_code == 401
        client.cookies.clear()
        enter(client)
        assert client.get("/api/me").status_code == 200


def test_the_cookie_of_older_versions_still_works(client: TestClient) -> None:
    signer = SessionSigner(TEST_SECRET_KEY)
    payload = str(int(time.time()))
    old = f"{payload}.{signer._signature(payload)}"  # pyright: ignore[reportPrivateUsage]
    client.cookies.set(COOKIE_NAME, old)
    assert client.get("/api/me").status_code == 200


# --- O que chega ---


def test_a_huge_body_is_refused_before_the_login(client: TestClient) -> None:
    big = b'{"password": "' + b"a" * SMALL + b'"}'
    response = client.post("/api/login", content=big, headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert response.json()["ok"] is False

    def chunks() -> Iterator[bytes]:  # sem Content-Length
        for _ in range(12):
            yield b"a" * 100_000

    headers = {"content-type": "application/json"}
    assert client.post("/api/login", content=chunks(), headers=headers).status_code == 413


def test_a_file_still_fits(client: TestClient) -> None:
    headers = {"authorization": f"Bearer {TEST_TOKEN}"}
    body = {"name": "x.csv", "content": "A" * 3_000_000}
    assert client.post("/api/faturas/ler", json=body, headers=headers).status_code == 400


def test_docs_are_closed_in_production(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, env=Environment.production, **STRONG)
    settings.web_dir.mkdir(parents=True, exist_ok=True)
    (settings.web_dir / "index.html").write_text("app", encoding="utf-8")
    with TestClient(create_app(settings)) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert "swagger" not in client.get(path).text.lower()
            assert "paths" not in client.get(path).text


def test_the_token_is_a_shortcut(client: TestClient) -> None:
    headers = {"authorization": f"Bearer {TEST_TOKEN}"}
    client.post("/api/tarefas/add", json={"title": "Pão"}, headers=headers)
    found = client.post("/api/atividade/listar", json={}, headers=headers).json()["data"]
    assert found[0]["source"] == "shortcut"
