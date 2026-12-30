"""Busca pelo sentido. FIXED_NOW é terça-feira, 17/11/2026."""

import json
import threading
from collections.abc import Callable, Iterator, Sequence
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

import pytest

from jarvis.assistant.embed import OllamaEmbedder
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.assistant.tools import tool_map
from jarvis.core.command import Command, Response
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.embedder import Vector
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.core.text import plain
from jarvis.modules import build_registry
from jarvis.modules.search import meaning
from jarvis.modules.search.module import SearchModule
from tests.conftest import FIXED_NOW, TEST_PASSWORD, make_settings
from tests.unit.test_assistant import FakeModel, say, use

CONCEPTS = [("dormi", "sono", "noite"), ("carro", "oleo"), ("commit", "versao"), ("viagem",)]


class FakeEmbedder:
    """Um número por assunto: 1 se o texto fala dele. O último é o "nenhum destes"."""

    name = "de-mentira"

    def __init__(self) -> None:
        self.ready = False
        self.broken = False
        self.learned: list[str] = []

    def _vector(self, text: str) -> Vector:
        if self.broken:
            self.ready = False
            raise JarvisError("desligado")
        self.ready = True
        words = plain(text)
        found = [float(any(word in words for word in concept)) for concept in CONCEPTS]
        size = sum(found) ** 0.5
        return [value / size for value in found] + [0.0] if size else [*found, 1.0]

    def texts(self, texts: Sequence[str]) -> list[Vector]:
        vectors = [self._vector(text) for text in texts]
        self.learned += texts
        return vectors

    def question(self, text: str) -> Vector:
        return [*self._vector(text)[:-1], 0.0]


@pytest.fixture
def fake() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def registry(db: Database, fake: FakeEmbedder) -> ModuleRegistry:
    registry = build_registry(embedder=fake)
    registry.init_all(db)
    return registry


def search_of(registry: ModuleRegistry) -> SearchModule:
    return cast(SearchModule, registry.get("busca"))


type Run = Callable[..., Any]


@pytest.fixture
def ctx(db: Database, settings: Settings) -> Context:
    return Context.create(db, settings.zone, FIXED_NOW)


@pytest.fixture
def run(registry: ModuleRegistry, ctx: Context) -> Run:
    def call(module: str, action: str, **args: Any) -> Response[Any]:
        return registry.dispatch(Command(module=module, action=action, args=args), ctx)

    return call


def vectors(db: Database) -> int:
    return len(db.query("SELECT hash FROM search_vectors"))


def test_finds_by_meaning_in_everything_the_person_wrote(run: Run) -> None:
    run("revisao", "anotar", text="Dormi mal e a prova foi ruim")
    run("aprendizado", "anotar", title="Desfazer um commit", body="git reset --soft HEAD~1")
    run("memoria", "guardar", text="O óleo do carro é 5W30")
    run("metas", "criar", title="Viagem para o Chile", measure="money", target=5000)
    run("tarefas", "add", title="Lavar o carro")

    response = run("busca", "sentido", text="como foi meu sono")
    assert [(h.kind, h.date) for h in response.data] == [("day", date(2026, 11, 17))]
    assert "Diário, 17/11/2026: Dormi mal" in response.message
    # O texto inteiro vai para a IA; a tela recebe só o título.
    assert "git reset --soft" in run("busca", "sentido", text="voltar a versão").message
    assert {h.kind for h in run("busca", "sentido", text="carro").data} == {"fact", "task"}
    nothing = run("busca", "sentido", text="time de futebol")
    assert nothing.ok and nothing.data == []


def test_each_text_is_learned_once_and_forgotten_with_its_owner(
    run: Run, registry: ModuleRegistry, ctx: Context, fake: FakeEmbedder, db: Database
) -> None:
    keep_up = search_of(registry).keep_up
    run("tarefas", "add", title="Lavar o carro")
    run("tarefas", "feito", id=1)
    run("tarefas", "add", title="Lavar o carro", due_date="2026-11-20")
    fact = run("memoria", "guardar", text="Durmo melhor sem café à noite").data
    keep_up(ctx)
    keep_up(ctx)
    assert len(fake.learned) == 2 == vectors(db)
    # A mesma tarefa aparece uma vez, e a que está em aberto vem na frente.
    assert [(h.id, h.done) for h in run("busca", "sentido", text="carro").data] == [(2, False)]

    run("memoria", "editar", id=fact.id, text="Durmo melhor no escuro à noite")
    keep_up(ctx)
    assert vectors(db) == 2 and len(fake.learned) == 3
    run("memoria", "esquecer", id=fact.id)
    assert run("busca", "sentido", text="sono").data == []
    assert vectors(db) == 1


def test_many_texts_are_learned_a_little_at_a_time(
    run: Run,
    registry: ModuleRegistry,
    ctx: Context,
    db: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(meaning, "PER_TURN", 20)
    for i in range(30):
        run("tarefas", "add", title=f"Tarefa {i}")
    search_of(registry).keep_up(ctx)
    assert vectors(db) == 20
    run("busca", "sentido", text="carro")  # quem procura não espera por todos
    assert vectors(db) == 28


def test_without_the_model_the_rest_keeps_working(
    run: Run, registry: ModuleRegistry, ctx: Context, fake: FakeEmbedder
) -> None:
    # A IA só vê a ferramenta depois que o modelo responde.
    assert "busca_sentido" not in tool_map(registry)
    search_of(registry).keep_up(ctx)
    assert "busca_sentido" in tool_map(registry) and "busca_tudo" not in tool_map(registry)

    fake.broken = True
    run("tarefas", "add", title="Lavar o carro")
    search_of(registry).keep_up(ctx)  # não lança
    assert run("busca", "sentido", text="carro").data == []
    assert "busca_sentido" not in tool_map(registry)
    assert len(run("busca", "tudo", text="carro").data) == 1

    off = build_registry()
    assert not search_of(off).available()
    search_of(off).keep_up(ctx)


@pytest.fixture
def ollama() -> Iterator[tuple[str, list[dict[str, Any]], dict[str, Any]]]:
    """Um Ollama de mentira: (endereço, pedidos recebidos, como responder)."""
    asked: list[dict[str, Any]] = []
    how: dict[str, Any] = {"status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            asked.append({"path": self.path, **body})
            answer = how.get("answer") or {"embeddings": [[1.0, 0.0] for _ in body["input"]]}
            payload = json.dumps(answer).encode()
            self.send_response(how["status"])
            self.send_header("content-length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", asked, how
    server.shutdown()
    server.server_close()


def test_talks_to_ollama_on_the_processor(
    ollama: tuple[str, list[dict[str, Any]], dict[str, Any]],
) -> None:
    url, asked, _ = ollama
    embedder = OllamaEmbedder(url, "modelo")
    assert not embedder.ready
    assert embedder.texts(["um", "dois"]) == [[1.0, 0.0], [1.0, 0.0]]
    assert embedder.question("três") == [1.0, 0.0] and embedder.ready
    assert asked[0]["path"] == "/api/embed" and asked[0]["options"] == {"num_gpu": 0}
    assert asked[0]["input"][1].endswith("dois") and asked[1]["input"][0].endswith("três")
    # Quem pergunta e quem responde se apresentam de jeitos diferentes ao modelo.
    assert asked[0]["input"][0].split("um")[0] != asked[1]["input"][0].split("três")[0]


@pytest.mark.parametrize(
    "how", [{"status": 404}, {"status": 200, "answer": {"embeddings": []}}, {"status": 500}]
)
def test_a_missing_model_is_not_asked_again_right_away(
    ollama: tuple[str, list[dict[str, Any]], dict[str, Any]],
    how: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url, asked, answers = ollama
    answers.update(how)
    embedder = OllamaEmbedder(url, "modelo")
    for _ in range(3):
        with pytest.raises(JarvisError):
            embedder.question("oi")
    assert len(asked) == 1 and not embedder.ready
    answers.clear()
    answers["status"] = 200
    monkeypatch.setattr("jarvis.assistant.embed.time.monotonic", lambda: 1e12)
    assert embedder.question("oi") and embedder.ready


def test_the_server_learns_in_the_background(
    tmp_path: Any, ollama: tuple[str, list[dict[str, Any]], dict[str, Any]]
) -> None:
    import time

    from fastapi.testclient import TestClient

    from jarvis.api.app import create_app

    url, asked, _ = ollama
    settings = make_settings(tmp_path / "data", ai_model="ia", ai_url=url)
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        assert client.post("/api/login", json={"password": TEST_PASSWORD}).status_code == 200
        deadline = time.monotonic() + 5
        while not asked and time.monotonic() < deadline:
            time.sleep(0.01)
        assert asked and asked[0]["path"] == "/api/embed"
        client.post("/api/tarefas/add", json={"title": "Lavar o carro"})
        found = client.post("/api/busca/sentido", json={"text": "automóvel"}).json()
        assert [hit["title"] for hit in found["data"]] == ["Lavar o carro"]


def test_when_the_words_find_nothing_the_meaning_is_tried(
    run: Run, registry: ModuleRegistry, ctx: Context, db: Database
) -> None:
    ConversationStore.init(db)
    run("revisao", "anotar", text="Dormi mal e a prova foi ruim")
    search_of(registry).keep_up(ctx)
    model = FakeModel(
        use(("aprendizado_buscar", {"text": "sono"})),
        say("Você dormiu mal hoje."),
    )
    turn = Assistant(registry, model, "Ana").ask(ctx, "o que eu escrevi sobre sono?")
    assert [f"{a.module}.{a.action}" for a in turn.actions] == [
        "aprendizado.buscar",
        "busca.sentido",
    ]
    read = [m["content"] for m in model.requests[-1] if m["role"] == "tool"]
    assert len(read) == 1 and "Dormi mal e a prova" in read[0]


def test_the_ai_sees_a_little_more_than_the_screen(
    run: Run, fake: FakeEmbedder, monkeypatch: pytest.MonkeyPatch
) -> None:
    run("tarefas", "add", title="Lavar o carro")
    monkeypatch.setattr(fake, "question", lambda text: [0.0, 0.3, 0.0, 0.0, 0.0])  # pyright: ignore
    doubtful = run("busca", "sentido", text="automóvel")
    assert doubtful.data == [] and "Lavar o carro" in doubtful.message
    monkeypatch.setattr(fake, "question", lambda text: [0.0, 0.2, 0.0, 0.0, 0.0])  # pyright: ignore
    assert "Lavar o carro" not in run("busca", "sentido", text="automóvel").message
