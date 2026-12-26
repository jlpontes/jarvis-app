"""A memória: só o que a pessoa disse, fácil de achar, corrigir e apagar."""

from typing import Any

import pytest

from jarvis.core.command import Response
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.modules.memory.models import Fact
from jarvis.modules.memory.module import IN_VIEW, MemoryModule
from tests.conftest import FIXED_NOW, Dispatch


@pytest.fixture
def ctx(db: Database, settings: Settings) -> Context:
    return Context.create(db, settings.zone, FIXED_NOW)


def ok(dispatch: Dispatch, action: str, **args: Any) -> Response[Any]:
    response = dispatch("memoria", action, **args)
    assert response.ok, response.message
    return response


def facts(dispatch: Dispatch, text: str = "") -> list[Fact]:
    return ok(dispatch, "listar", text=text).data or []


def test_keep_find_fix_and_forget(dispatch: Dispatch) -> None:
    ok(dispatch, "guardar", text="A minha vaga na garagem é a 37")
    ok(dispatch, "guardar", text="Calço 42")
    assert ok(dispatch, "listar", text="vaga").message == "#1 A minha vaga na garagem é a 37"
    assert [f.id for f in facts(dispatch)] == [2, 1]
    assert ok(dispatch, "editar", id=2, text="Calço 43").message == "Agora sei: Calço 43"
    ok(dispatch, "esquecer", id=1)
    assert [f.text for f in facts(dispatch)] == ["Calço 43"]
    assert ok(dispatch, "listar", text="vaga").message == "Nada guardado sobre isso."
    assert not dispatch("memoria", "esquecer", id=1).ok


def test_the_same_fact_is_kept_once(dispatch: Dispatch) -> None:
    ok(dispatch, "guardar", text="Calço 42")
    assert "já estava" in ok(dispatch, "guardar", text="calço 42").message
    assert len(facts(dispatch)) == 1


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("A senha do banco é 1234", False),
        ("senha do wifi: batata", False),
        ("O PIN do portão é 4455", False),
        ("Meu cartão é 4111 1111 1111 1111", False),
        ("A senha do wifi está no papel da geladeira", True),
        ("A senha do cofre é com a Ana", True),
        ("O telefone da oficina é +55 11 99999-0000", True),
        ("O apartamento é o 1204, bloco B", True),
    ],
)
def test_secrets_stay_out(dispatch: Dispatch, text: str, kept: bool) -> None:
    assert dispatch("memoria", "guardar", text=text).ok is kept
    ok(dispatch, "guardar", text="Outra coisa")
    assert dispatch("memoria", "editar", id=1, text=text).ok is kept


def test_the_conversation_always_has_the_newest(ctx: Context, dispatch: Dispatch) -> None:
    module = MemoryModule()
    assert module.ai_context(ctx) is None
    ok(dispatch, "guardar", text="Calço 42")
    assert module.ai_context(ctx) == "Na memória, dito pela pessoa: #1 Calço 42"
    for i in range(20):
        ok(dispatch, "guardar", text=f"Fato {i} " + "muito comprido " * 10)
    said = module.ai_context(ctx) or ""
    assert "Fato 19" in said and "Calço 42" not in said
    assert "memoria_listar encontra" in said and len(said) < IN_VIEW + 200


def test_the_search_finds_it(dispatch: Dispatch) -> None:
    ok(dispatch, "guardar", text="A oficina do Beto fica na rua do mercado")
    hits: list[Any] = dispatch("busca", "tudo", text="oficina").data or []
    [hit] = hits
    assert (hit.kind, hit.id, hit.title) == ("fact", 1, "A oficina do Beto fica na rua do mercado")
