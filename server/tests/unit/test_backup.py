"""Backup e restore: sempre em pastas temporárias, nunca em ~/.jarvis-app."""

import io
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from jarvis.cli import main
from jarvis.core import backup as backups
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError

NOW = datetime(2026, 11, 17, 3, 0, tzinfo=UTC)


# O backup é do core: não depende de nenhum módulo, então os testes usam uma tabela própria.
DEMO_SQL = "CREATE TABLE things (id INTEGER PRIMARY KEY, title TEXT NOT NULL);"


def _make_db(path: Path, titles: list[str]) -> None:
    with Database.open(path) as db:
        db.migrate("demo", 1, DEMO_SQL)
        for title in titles:
            db.execute("INSERT INTO things (title) VALUES (?)", (title,))


def _titles(path: Path) -> list[str]:
    with Database.open(path) as db:
        return [row["title"] for row in db.query("SELECT title FROM things ORDER BY id")]


def test_backup_is_consistent_while_the_db_is_open_in_wal(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    with Database.open(db_path) as live:  # API "rodando", com escrita ainda no -wal
        live.execute("INSERT INTO things (title) VALUES (?)", ("b",))
        result = backups.backup(db_path, tmp_path / "bk", NOW)
    assert result.path.name == "jarvis-2026-11-17-030000.db"
    assert _titles(result.path) == ["a", "b"]
    # Um arquivo só, sem .partial nem -wal/-shm sobrando ao lado.
    assert [p.name for p in (tmp_path / "bk").iterdir()] == [result.path.name]
    if sys.platform != "win32":  # lá quem protege é a pasta do usuário
        assert result.path.stat().st_mode & 0o077 == 0  # ninguém além do dono lê


def test_backup_keeps_days_and_months(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    bk = tmp_path / "bk"
    for day in range(40):  # 17/11 a 26/12
        backups.backup(db_path, bk, NOW + timedelta(days=day), keep=14)
    days = [p.name[7:17] for p in backups.list_backups(bk)]
    # O último de novembro e os 14 dias mais novos.
    assert days == ["2026-11-30", *(f"2026-12-{d}" for d in range(13, 27))]
    assert not backups.has_backup_for(bk, NOW.date())


def test_a_day_of_many_installs_does_not_erase_the_past(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    bk = tmp_path / "bk"
    for day in range(5):
        backups.backup(db_path, bk, NOW + timedelta(days=day), keep=5)
    for minute in range(1, 9):
        backups.backup(db_path, bk, NOW + timedelta(days=4, minutes=minute), keep=5)
    names = [p.name[7:17] for p in backups.list_backups(bk)]
    assert sorted(set(names)) == [f"2026-11-{d}" for d in range(17, 22)]
    assert names.count("2026-11-21") == 5


def test_backup_of_missing_db_fails(tmp_path: Path) -> None:
    with pytest.raises(JarvisError, match="Banco não encontrado"):
        backups.backup(tmp_path / "nada.db", tmp_path / "bk", NOW)


def test_restore_brings_data_back_and_saves_the_current_db(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    bk = tmp_path / "bk"
    _make_db(db_path, ["a", "b"])
    saved = backups.backup(db_path, bk, NOW).path
    with Database.open(db_path) as db:
        db.execute("DELETE FROM things WHERE title = ?", ("b",))
        db.execute("INSERT INTO things (title) VALUES (?)", ("c",))

    safety = backups.restore(saved, db_path, bk, NOW + timedelta(hours=1))

    assert _titles(db_path) == ["a", "b"]
    assert safety is not None and safety.name.startswith("pre-restore-")
    assert _titles(safety) == ["a", "c"]
    # O pre-restore não conta para a rotação dos backups diários.
    assert backups.list_backups(bk) == [saved]


def test_restore_refuses_files_that_are_not_jarvis_databases(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    junk = tmp_path / "lixo.db"
    junk.write_bytes(b"isto nao e um banco" * 100)
    with pytest.raises(JarvisError, match="não é um banco SQLite válido"):
        backups.restore(junk, db_path, tmp_path / "bk", NOW)

    other = tmp_path / "outro.db"
    with Database.open(other) as db:
        db.execute("DROP TABLE schema_migrations")
        db.execute("CREATE TABLE x (y INTEGER)")
    with pytest.raises(JarvisError, match="não parece ser um banco do Jarvis"):
        backups.restore(other, db_path, tmp_path / "bk", NOW)

    assert _titles(db_path) == ["a"]  # nada mudou


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    return main(list(argv), out=out, err=err), out.getvalue(), err.getvalue()


def test_cli_backup_daily_and_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bk = tmp_path / "cli-backups"
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path / "cli-data"))
    monkeypatch.setenv("JARVIS_BACKUP_DIR", str(bk))
    assert _cli("tarefas", "add", "Comprar", "pão")[0] == 0

    code, out, _ = _cli("backup", "--daily")
    assert code == 0 and "Backup gravado" in out
    code, out, _ = _cli("backup", "--daily")
    assert code == 0 and "já existe" in out
    (saved,) = backups.list_backups(bk)

    assert _cli("tarefas", "remover", "1")[0] == 0
    code, out, _ = _cli("restore", str(saved))
    assert code == 0 and "restaurado" in out
    assert _cli("tarefas", "listar")[1].strip() == "#1 [ ] Comprar pão"


def test_cli_restore_of_missing_file_is_a_friendly_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path / "d"))
    code, _, err = _cli("restore", str(tmp_path / "nao-existe.db"))
    assert code == 1 and "Backup não encontrado" in err
