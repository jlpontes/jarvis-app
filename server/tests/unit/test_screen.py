"""Os blocos que a pessoa escolhe para Meu dia."""

import pytest

from jarvis.core.database import Database
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.screen.module import Block, Screen, chosen
from tests.conftest import Dispatch


def test_starts_empty_and_keeps_the_order(dispatch: Dispatch) -> None:
    assert dispatch("tela", "ver").data == Screen(blocks=[])
    assert dispatch("tela", "guardar", blocks=["months", "habits"]).ok
    assert dispatch("tela", "ver").data == Screen(blocks=[Block.months, Block.habits])
    assert dispatch("tela", "guardar", blocks=[]).ok
    assert dispatch("tela", "ver").data == Screen(blocks=[])


@pytest.mark.parametrize("blocks", [["months", "months"], ["relogio"]])
def test_refuses_repeated_and_unknown(dispatch: Dispatch, blocks: list[str]) -> None:
    assert dispatch("tela", "guardar", blocks=["north"]).ok
    assert not dispatch("tela", "guardar", blocks=blocks).ok
    assert dispatch("tela", "ver").data == Screen(blocks=[Block.north])


def test_a_retired_block_does_not_break_the_screen(registry: ModuleRegistry, db: Database) -> None:
    db.execute("INSERT INTO screen_blocks VALUES (0, 'antigo'), (1, 'north')")
    assert chosen(db) == [Block.north]
