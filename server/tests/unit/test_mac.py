"""A ponte com o jarvis-mac, usando um programinha falso no lugar do C++."""

import stat
import sys
from pathlib import Path

import pytest

from jarvis.core.command import Command
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.modules import build_registry


@pytest.fixture
def ctx(db: Database, settings: Settings) -> Context:
    return Context.create(db, settings.zone)


def fake_bin(tmp_path: Path, script: str) -> Path:
    if sys.platform == "win32":
        pytest.skip("as mãos são só do Mac")
    path = tmp_path / "jarvis-mac"
    path.write_text(f"#!/bin/sh\n{script}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_sends_the_command_as_json_and_types_the_answer(ctx: Context, tmp_path: Path) -> None:
    received = tmp_path / "recebido.json"
    answer = '{"ok": true, "message": "Volume em 30%.", "data": {"level": 30, "muted": false}}'
    registry = build_registry(fake_bin(tmp_path, f"cat > '{received}'; echo '{answer}'"))
    response = registry.dispatch(Command(module="mac", action="volume", args={"level": 30}), ctx)
    assert response.ok and response.data is not None and response.data.level == 30
    assert received.read_text() == '{"module": "mac", "action": "volume", "args": {"level": 30}}'


def test_refusal_from_cpp_reaches_the_person(ctx: Context, tmp_path: Path) -> None:
    answer = '{"ok": false, "message": "Não posso abrir isso.", "data": null}'
    registry = build_registry(fake_bin(tmp_path, f"echo '{answer}'; exit 1"))
    response = registry.dispatch(Command(module="mac", action="abrir", args={"app": "x"}), ctx)
    assert (response.ok, response.message) == (False, "Não posso abrir isso.")


@pytest.mark.parametrize("script", ["exit 3", "echo lixo", "echo '[]'", "echo '{}'"])
def test_broken_program_is_a_friendly_error(ctx: Context, tmp_path: Path, script: str) -> None:
    registry = build_registry(fake_bin(tmp_path, script))
    response = registry.dispatch(Command(module="mac", action="bateria"), ctx)
    assert not response.ok and "não responderam" in response.message


def test_not_installed(ctx: Context, tmp_path: Path) -> None:
    registry = build_registry(tmp_path / "nada")
    module = registry.get("mac")
    assert module is not None and not module.available()
    response = registry.dispatch(Command(module="mac", action="bateria"), ctx)
    assert not response.ok and "não estão instaladas" in response.message


@pytest.mark.parametrize("level", [-1, 101])
def test_volume_range(ctx: Context, level: int) -> None:
    response = build_registry().dispatch(
        Command(module="mac", action="volume", args={"level": level}), ctx
    )
    assert not response.ok and "Volume" in response.message
