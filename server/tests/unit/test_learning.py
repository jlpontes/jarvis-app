"""Diário de aprendizado. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from jarvis.core.command import Command
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.learning.privacy import looks_private
from tests.conftest import Dispatch


def ok(dispatch: Dispatch, action: str, module: str = "aprendizado", **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def test_search_ignores_accents_and_ranks(dispatch: Dispatch) -> None:
    ok(dispatch, "anotar", title="Índice acelera a busca", tags="SQL, bancos")
    ok(dispatch, "anotar", title="Índice composto", body="A ordem das colunas importa", tags="sql")
    ok(dispatch, "salvar", title="Subir o ambiente", body="1. Abrir\n2. Rodar", kind="guide")
    found = ok(dispatch, "buscar", text="como é o indice com colunas?").data
    assert [n.id for n in found.notes] == [2, 1]
    assert found.tags == ["sql", "bancos"] and found.total == 3
    assert [n.id for n in ok(dispatch, "buscar", tag="bancos").data.notes] == [1]
    assert [n.id for n in ok(dispatch, "buscar").data.notes] == [3, 2, 1]
    assert ok(dispatch, "buscar", text="%").data.total == 3
    assert "Nada anotado" in ok(dispatch, "buscar", text="culinária").message


def test_edit_keeps_the_date_and_the_recall(dispatch: Dispatch) -> None:
    note = ok(dispatch, "anotar", title="Rascunho").data
    assert note.next_recall == date(2026, 11, 19)
    edited = ok(dispatch, "salvar", id=1, title="Pronto", tags=["Git", "git"]).data
    assert (edited.date, edited.next_recall, edited.tags) == (note.date, note.next_recall, ["git"])
    assert ok(dispatch, "salvar", id=1, title="Pronto", recall=False).data.next_recall is None
    ok(dispatch, "remover", id=1)
    assert not dispatch("aprendizado", "salvar", id=1, title="x").ok


@pytest.mark.parametrize(
    "text",
    [
        "a senha: abacaxi",
        "rodei em 10.20.30.40",
        "falar com ana@empresa.com.br",
        "o servidor db01.corp caiu",
        "li o arquivo PROD.FOLHA.ENTRADA",
        "CPF 123.456.789-09",
        "chave a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6",
    ],
)
def test_company_data_is_refused_until_checked(dispatch: Dispatch, text: str) -> None:
    refused = dispatch("aprendizado", "anotar", title="Algo", body=text)
    assert not refused.ok and "diário é pessoal" in refused.message
    assert not dispatch("aprendizado", "anotar", title="Algo", body=text, checked=True).ok
    assert ok(dispatch, "salvar", title="Algo", body=text, checked=True).data.body == text


@pytest.mark.parametrize(
    "text",
    [
        "JCL tem três comandos: JOB, EXEC e DD.",
        "A versão 3.15 do Python e o SQL 2023",
        "Nunca guardar senha em texto puro",
        "O S.O. z/OS usa EBCDIC. COBOL também.",
        "https://docs.python.org/3/library/sqlite3.html",
    ],
)
def test_ordinary_notes_pass(text: str) -> None:
    assert looks_private(text) is None


def test_recall_comes_back_at_growing_intervals(
    db: Database, settings: Settings, registry: ModuleRegistry
) -> None:
    start = datetime(2026, 11, 17, 15, tzinfo=UTC)

    def do(days: int, action: str, **args: Any) -> Any:
        ctx = Context.create(db, settings.zone, start + timedelta(days=days))
        response = registry.dispatch(Command(module="aprendizado", action=action, args=args), ctx)
        assert response.ok, response.message
        return response

    def due(days: int) -> list[int]:
        return [n.id for n in do(days, "relembrar").data]

    do(0, "anotar", title="Primeira")
    do(0, "anotar", title="Segunda")
    assert due(1) == [] and due(2) == [1]
    assert do(2, "relembrei", id=1, remembered=True).message == "Volta em 26/11."
    assert due(2) == [] and due(3) == [2]  # uma por dia
    do(3, "relembrei", id=2, remembered=False)
    assert due(4) == [] and due(5) == [2]
    for day in (9, 30, 90, 240):
        last = do(day, "relembrei", id=1, remembered=True)
    assert last.message == "Essa já é sua." and last.data.next_recall is None


def test_week_review_shows_the_learnings(dispatch: Dispatch) -> None:
    ok(dispatch, "anotar", title="Índice composto")
    data = ok(dispatch, "semana", "revisao")
    assert [n.title for n in data.data.learnings] == ["Índice composto"]
    assert "Índice composto" in data.message
