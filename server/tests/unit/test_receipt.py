"""Comprovante em foto → rascunho de lançamento. A IA é falsa; FIXED_NOW é 17/11/2026."""

import base64
import json
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.assistant.llm import Message, ModelReply, OllamaModel, Tool
from jarvis.assistant.progress import Stop
from jarvis.assistant.receipt import MAX_IMAGE, Receipt, read_receipt
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.modules.finance.models import Kind
from tests.conftest import FIXED_NOW, TEST_TOKEN, Dispatch

JPEG = b"\xff\xd8\xff\xe0 foto"
HEADERS = {"authorization": f"Bearer {TEST_TOKEN}"}


class Reader:
    """Responde sempre a mesma leitura."""

    def __init__(self, **read: Any) -> None:
        self.read: dict[str, Any] = {
            "comprovante": True,
            "valor": "1.250,00",
            "data": "16/11/2026",
            "lugar": "Marcenaria Boa Vista",
            "entrou": "",
            **read,
        }
        self.image = ""

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        raise NotImplementedError

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        self.image = image
        return self.read


@pytest.fixture
def ctx(db: Database, dispatch: Dispatch, settings: Settings) -> Context:
    return Context.create(db, settings.zone, FIXED_NOW)


def look(ctx: Context, **read: Any) -> Receipt:
    return read_receipt(ctx, Reader(**read), JPEG)


def test_a_receipt_becomes_a_draft(ctx: Context, dispatch: Dispatch) -> None:
    found = look(ctx)
    assert (found.kind, found.amount_cents, found.date) == (
        Kind.expense, 1250_00, date(2026, 11, 16)
    )  # fmt: skip
    assert found.description == "Marcenaria Boa Vista" and found.repeated is None
    assert dispatch("financas", "listar").data == []  # nada foi gravado


@pytest.mark.parametrize(
    ("read", "field", "value"),
    [
        ({"valor": ""}, "amount_cents", None),
        ({"valor": "R$ 47,80"}, "amount_cents", 47_80),
        ({"valor": "muito"}, "amount_cents", None),
        ({"valor": "0,00"}, "amount_cents", None),
        ({"valor": "-5,00"}, "amount_cents", None),
        ({"data": ""}, "date", None),
        ({"data": "2026-11-05"}, "date", date(2026, 11, 5)),
        ({"data": "05/11/2026 19:41:07"}, "date", date(2026, 11, 5)),
        ({"data": "05.11.26 07:55"}, "date", date(2026, 11, 5)),
        ({"data": "5 nov 2026 - 09:14"}, "date", date(2026, 11, 5)),
        ({"data": "5 de Novembro de 2026"}, "date", date(2026, 11, 5)),
        ({"data": "05/NOV/2026"}, "date", date(2026, 11, 5)),
        ({"data": "05/11 09:14"}, "date", date(2026, 11, 5)),
        ({"data": "20 dez"}, "date", date(2025, 12, 20)),
        ({"data": "05/11 14h30"}, "date", date(2026, 11, 5)),  # 14 é a hora, não o ano
        ({"data": "5 nov, 14h30"}, "date", date(2026, 11, 5)),
        ({"data": "2026 19:41:07"}, "date", None),  # o dia ficou fora da foto
        ({"data": "31/02/2026"}, "date", None),
        ({"data": "16/12/2026"}, "date", None),  # no futuro: leu errado
        ({"data": "16/11/2020"}, "date", None),
        ({"lugar": "  "}, "description", None),
        ({"lugar": "PADARIA DO SOL LTDA"}, "description", "Padaria do Sol"),
        ({"lugar": "PADARIA DO SOL LTDA"}, "category", "alimentação"),
        ({"lugar": "iFood"}, "description", "iFood"),
        ({"entrou": "Pix recebido"}, "kind", Kind.income),
        ({"entrou": "Você recebeu"}, "category", None),
        ({"entrou": "Recebido por: Loja"}, "kind", Kind.expense),
        ({"entrou": "CREDITO A VISTA"}, "kind", Kind.expense),
    ],
)
def test_what_cannot_be_read_stays_empty(
    ctx: Context, read: dict[str, Any], field: str, value: object
) -> None:
    assert getattr(look(ctx, **read), field) == value


def test_warns_about_an_entry_that_already_exists(ctx: Context, dispatch: Dispatch) -> None:
    dispatch("financas", "add", description="Armário", amount=1250, date="2026-11-14")
    assert look(ctx).repeated == "Armário"
    assert look(ctx, valor="1.250,01").repeated is None
    assert look(ctx, entrou="Pix recebido").repeated is None
    assert look(ctx, data="10/11/2026").repeated is None


def test_refuses_what_is_not_a_receipt(ctx: Context) -> None:
    with pytest.raises(JarvisError, match="Não achei um comprovante"):
        look(ctx, comprovante=False)
    with pytest.raises(JarvisError, match="JPEG, PNG ou WebP"):
        read_receipt(ctx, Reader(), b"%PDF-1.7")
    with pytest.raises(JarvisError, match="ainda está agendado"):
        look(ctx, agendado=True)


def test_nothing_is_kept_from_a_sideways_photo(ctx: Context) -> None:
    found = look(ctx, deitada=True)
    assert found.sideways and (found.amount_cents, found.date, found.description) == (None,) * 3


def test_route(settings: Settings) -> None:
    reader = Reader(data="")
    url = "/api/assistant/receipt"
    with TestClient(create_app(settings, model=reader)) as client:
        done = client.post(url, content=JPEG, headers=HEADERS)
        assert done.status_code == 200 and done.json()["data"]["amount_cents"] == 1250_00
        assert base64.b64decode(reader.image) == JPEG
        assert client.post(url, content=JPEG).status_code == 401
        big = client.post(url, content=JPEG + bytes(MAX_IMAGE), headers=HEADERS)
        assert big.status_code == 400 and "8 MB" in big.json()["message"]


def test_the_model_answers_in_the_agreed_format(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, Any]] = []
    answers = [json.dumps({"valor": "1,00"}), "{cortado", "[]", "{cortado", "{}"]

    def post(self: OllamaModel, body: dict[str, Any]) -> dict[str, Any]:
        sent.append(body)
        return {"message": {"content": answers.pop(0)}}

    monkeypatch.setattr(OllamaModel, "_post", post)
    model = OllamaModel("http://127.0.0.1:1", "teste")
    assert model.look("leia", "aW1n", {"type": "object"}) == {"valor": "1,00"}
    assert sent[0]["messages"][0]["images"] == ["aW1n"] and sent[0]["format"] == {"type": "object"}
    assert "tools" not in sent[0]  # ler uma imagem nunca executa nada
    with pytest.raises(JarvisError, match="não conseguiu ler"):
        model.look("leia", "aW1n", {})
    assert model.look("leia", "aW1n", {}) == {}
