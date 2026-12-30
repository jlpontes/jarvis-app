"""A pasta de entrada. Cada teste usa a sua, dentro de uma pasta temporária."""

import base64
import json
import os
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.inbox.module import InboxModule
from tests.conftest import FIXED_NOW, Dispatch

NOW = FIXED_NOW.timestamp()
CSV = b"date,title,amount\n2026-11-10,Padaria Sol,12.50\n"
BACKUP: dict[str, Any] = {"version": 3, "format": "gymapp-backup", "sessions": [], "body": []}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "entrada"
    path.mkdir()
    return path


def put(folder: Path, name: str, data: bytes = CSV, age: float = 60) -> Path:
    path = folder / name
    path.write_bytes(data)
    os.utime(path, (NOW - age, NOW - age))
    return path


def names(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def collect(registry: ModuleRegistry, db: Database) -> None:
    entrance = registry.get("entrada")
    assert isinstance(entrance, InboxModule)
    entrance.collect(Context.create(db, ZoneInfo("America/Sao_Paulo"), FIXED_NOW))


def test_without_the_folder_nothing_happens(dispatch: Dispatch) -> None:
    assert ok(dispatch, "entrada", "listar").data == []
    assert ok(dispatch, "sugestoes", "listar").data == []


def test_statement_waits_for_the_person(dispatch: Dispatch, folder: Path) -> None:
    put(folder, "Fatura & cia.csv")
    offer = ok(dispatch, "sugestoes", "listar").data[0]
    assert offer.link == "/faturas?entrada=Fatura%20%26%20cia.csv"
    content = ok(dispatch, "entrada", "abrir", name="Fatura & cia.csv").data.content
    assert base64.b64decode(content) == CSV
    assert ok(dispatch, "faturas", "resumo").data.statements == []  # nada gravado ainda

    ok(dispatch, "entrada", "guardar", name="Fatura & cia.csv")
    assert names(folder) == ["Lidos/Fatura & cia.csv"]
    put(folder, "Fatura & cia.csv")
    ok(dispatch, "entrada", "guardar", name="Fatura & cia.csv")
    assert names(folder) == ["Lidos/Fatura & cia (2).csv", "Lidos/Fatura & cia.csv"]


def test_only_complete_common_files(dispatch: Dispatch, folder: Path, tmp_path: Path) -> None:
    put(folder, "copiando.csv", age=1)
    put(folder, "vazio.csv", b"")
    put(folder, ".oculto.csv")
    put(folder, "foto.png")
    secret = put(tmp_path, "fora.csv")
    (folder / "atalho.csv").symlink_to(secret)
    assert ok(dispatch, "entrada", "listar").data == []
    for name in ("../fora.csv", "atalho.csv", str(secret)):
        assert not dispatch("entrada", "abrir", name=name).ok
        assert not dispatch("entrada", "guardar", name=name).ok
    assert secret.exists()


def test_backup_comes_in_alone(registry: ModuleRegistry, db: Database, folder: Path) -> None:
    put(folder, "gymapp.json", json.dumps(BACKUP).encode())
    put(folder, "outra.json", b'{"a": 1}')
    put(folder, "lista.json", b"[1, 2]")
    put(folder, "quebrado.json", b"{")
    put(folder, "fatura.csv")
    collect(registry, db)
    assert names(folder) == [
        "Lidos/gymapp.json",
        "Não reconhecidos/lista.json",
        "Não reconhecidos/outra.json",
        "Não reconhecidos/quebrado.json",
        "fatura.csv",
    ]
