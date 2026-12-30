"""A cópia cifrada: fecha, abre só com a senha e volta para o lugar."""

import base64
import io
import sqlite3
import unicodedata
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.cli import main
from jarvis.core import backup as backups
from jarvis.core import sealed
from jarvis.core.errors import JarvisError
from tests.conftest import TEST_TOKEN, make_settings
from tests.unit.test_backup import _make_db, _titles  # pyright: ignore[reportPrivateUsage]

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
PASSPHRASE = "uma frase bem comprida"
AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


def test_only_the_passphrase_opens_it() -> None:
    blob = sealed.seal(b"salario 1234", PASSPHRASE)
    assert b"salario" not in blob
    assert sealed.unseal(blob, PASSPHRASE) == b"salario 1234"
    with pytest.raises(JarvisError, match="Senha errada"):
        sealed.unseal(blob, PASSPHRASE + "x")
    assert sealed.seal(b"salario 1234", PASSPHRASE) != blob  # sal e nonce novos a cada vez


@pytest.mark.parametrize("position", [20, 30, 40, -1])  # sal, nonce, conteúdo e assinatura
def test_a_changed_byte_is_noticed(position: int) -> None:
    blob = bytearray(sealed.seal(b"x" * 100, PASSPHRASE))
    blob[position] ^= 1
    with pytest.raises(JarvisError, match="danificado"):
        sealed.unseal(bytes(blob), PASSPHRASE)


def test_accents_typed_on_mac_and_on_windows_are_the_same_passphrase() -> None:
    word = "coração de leão"
    blob = sealed.seal(b"x", unicodedata.normalize("NFD", word))
    assert sealed.unseal(blob, unicodedata.normalize("NFC", word)) == b"x"


def test_strange_files_are_refused_without_heavy_work() -> None:
    blob = sealed.seal(b"x", PASSPHRASE)
    absurd = blob[: len(sealed.MAGIC)] + bytes([40]) + blob[len(sealed.MAGIC) + 1 :]
    for bad in (b"", b"qualquer coisa", blob[:15], absurd):
        with pytest.raises(JarvisError, match="não é uma cópia cifrada"):
            sealed.unseal(bad, PASSPHRASE)


def test_short_passphrase_is_refused(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    with pytest.raises(JarvisError, match="pelo menos 12"):
        backups.sealed_copy(db_path, "curta")


def test_copy_and_restore_on_another_computer(tmp_path: Path) -> None:
    here, away, there = tmp_path / "aqui", tmp_path / "pendrive", tmp_path / "outro-pc"
    here.mkdir()
    away.mkdir()
    _make_db(here / "jarvis.db", ["a", "ção"])
    saved = backups.save_sealed(here / "jarvis.db", away, PASSPHRASE, NOW).path
    assert saved.name == "jarvis-2026-12-29-090000.jarvis"
    assert [p.name for p in away.iterdir()] == [saved.name]
    assert {p.name for p in here.iterdir()} <= {"jarvis.db", "jarvis.db-wal", "jarvis.db-shm"}

    target = there / "jarvis.db"
    assert backups.is_sealed(saved)
    assert backups.restore_sealed(saved, PASSPHRASE, target, there / "bk", NOW) is None
    assert _titles(target) == ["a", "ção"]
    assert [p.name for p in there.iterdir() if p.is_dir()] == []


def test_wrong_passphrase_changes_nothing(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    saved = backups.save_sealed(db_path, tmp_path, PASSPHRASE, NOW).path
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO things (title) VALUES ('b')")
    conn.close()
    with pytest.raises(JarvisError, match="Senha errada"):
        backups.restore_sealed(saved, "outra senha qualquer", db_path, tmp_path / "bk", NOW)
    assert _titles(db_path) == ["a", "b"]
    assert not (tmp_path / "bk").exists()


def test_missing_folder_is_not_created(tmp_path: Path) -> None:
    db_path = tmp_path / "jarvis.db"
    _make_db(db_path, ["a"])
    with pytest.raises(JarvisError, match="não está disponível"):
        backups.save_sealed(db_path, tmp_path / "disco-desligado", PASSPHRASE, NOW)
    assert not (tmp_path / "disco-desligado").exists()


def test_old_copies_follow_the_backup_rule_and_leave_backups_alone(tmp_path: Path) -> None:
    db_path, folder = tmp_path / "jarvis.db", tmp_path / "bk"
    _make_db(db_path, ["a"])
    plain = backups.backup(db_path, folder, NOW - timedelta(days=300)).path
    for day in range(4):
        backups.save_sealed(db_path, folder, PASSPHRASE, NOW + timedelta(days=day), keep=1)
    names = [p.name[7:17] for p in backups.list_backups(folder, suffix=backups.SEALED_SUFFIX)]
    assert names == ["2026-12-31", "2027-01-01"]  # o último do mês e o mais novo
    assert backups.list_backups(folder) == [plain]


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    return main(list(argv), out=out, err=err), out.getvalue(), err.getvalue()


def _answers(monkeypatch: pytest.MonkeyPatch, *answers: str) -> None:
    pending = iter(answers)
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": next(pending))


def test_cli_copy_and_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path / "dados"))
    away = tmp_path / "pendrive"
    away.mkdir()
    assert _cli("tarefas", "add", "Comprar", "pão")[0] == 0

    _answers(monkeypatch, PASSPHRASE, "diferente da outra")
    code, _, err = _cli("backup", "--copia", str(away))
    assert code == 1 and "não são iguais" in err and list(away.iterdir()) == []

    _answers(monkeypatch, PASSPHRASE, PASSPHRASE)
    code, out, _ = _cli("backup", "--copia", str(away))
    assert code == 0 and "Cópia cifrada gravada" in out
    (saved,) = away.iterdir()

    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path / "outro-computador"))
    _answers(monkeypatch, PASSPHRASE)
    code, out, _ = _cli("restore", str(saved))
    assert code == 0 and "restaurado" in out
    assert _cli("tarefas", "listar")[1].strip() == "#1 [ ] Comprar pão"


def test_daily_backup_also_writes_the_copy_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    away = tmp_path / "disco"
    monkeypatch.setenv("JARVIS_DATA_DIR", str(tmp_path / "dados"))
    monkeypatch.setenv("JARVIS_COPY_DIR", str(away))
    monkeypatch.setenv("JARVIS_COPY_PASSWORD", PASSPHRASE)
    assert _cli("tarefas", "add", "x")[0] == 0

    # Disco desligado: o backup de sempre sai, e a falta da cópia aparece no log.
    code, out, err = _cli("backup", "--daily")
    assert code == 1 and "Backup gravado" in out and "não está disponível" in err

    away.mkdir()  # ligou o disco: a próxima conferência grava
    code, out, _ = _cli("backup", "--daily")
    assert code == 0 and "já existe" in out and "Cópia cifrada gravada" in out
    code, out, _ = _cli("backup", "--daily")
    assert code == 0 and "Cópia" not in out
    (saved,) = away.iterdir()
    assert sealed.unseal(saved.read_bytes(), PASSPHRASE).startswith(b"SQLite format 3")


def test_download_from_the_app(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "data")
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/copy", json={"password": PASSPHRASE}).status_code == 401
        client.post("/api/tarefas/add", json={"title": "Comprar pão"}, headers=AUTH)

        short = client.post("/api/copy", json={"password": "curta"}, headers=AUTH)
        assert short.status_code == 400 and "pelo menos 12" in short.json()["message"]

        response = client.post("/api/copy", json={"password": PASSPHRASE}, headers=AUTH)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].endswith('.jarvis"')
    copy = tmp_path / "baixado.jarvis"
    copy.write_bytes(response.content)
    restored = tmp_path / "outro" / "jarvis.db"
    backups.restore_sealed(copy, PASSPHRASE, restored, tmp_path / "bk", NOW)
    with sqlite3.connect(restored) as conn:
        assert conn.execute("SELECT title FROM tasks").fetchall() == [("Comprar pão",)]
    conn.close()


# Um banco de verdade, cifrado num Mac na versão 1.0.46. NUNCA gerar de novo: se este teste
# quebrar, as cópias que já estão guardadas por aí deixaram de abrir.
MADE_ON_A_MAC = """
SkFSVklTAAERbc1LnSfD4UYP28t+m8toJncEUlAjDPU1bHocoyfiIzv5XcGJhCigxitIlUdhv5FaapWkyCognu/f
+cB69AUBHXZkqVUU+spumYcpa8QGR6J1hshkAgsSYN2Po5ro7jt5MZWP9+9VNZ2AcnAboiVIVmUdvmNDOZDsaomL
I2X/V3k84iYrWX3Jaw7181wP0p+AyPcBHUimM7zgtjMqkUIQ6WkMXUV5J32AN20B8H2CA025UUqYHKfVOavPjtlv
k/8OgHC5R914dJQV5WkmYq7J2ideyo+n+G7/jRmm3IhEh/HP1/9Y/epeMiifDIfY2XcoMPwkBMJV4F3FPAqlRPQD
bvMVDgIPrr+0oXyW7IqAgVYj1iZoRd0XU2C1C6cYkjsOeiMfpMOT5C47rl0dhq8dr1xDepuC+HK7e+Nh++8LYowT
PCc2O+wSSZhahbv5G6cROoF+oBic/E+2tjhYv4Z22/5mcoETrWAUR6r4SMH5FJF3/ihg4NN43mUq7FMDGaWCY0me
wSDGYquj0SYstf6OkVTZDMkLL+FxUxO8EYXcidmGUEnMbbc8NXe/aZGH0VAkle1FYCfDVwqS/11ENC4XNLrLLtsB
g7AAX9Mh4eNnTuUuB6DHzseqCQ2JGtdWZLbEYHMsaJeuzItUGeM7W1UNFV1h8OcearIs/t3iTyo=
"""


def test_a_copy_made_on_a_mac_opens_anywhere(tmp_path: Path) -> None:
    source, db_path = tmp_path / "x.jarvis", tmp_path / "jarvis.db"
    source.write_bytes(base64.b64decode(MADE_ON_A_MAC))
    backups.restore_sealed(source, "senha com ação", db_path, tmp_path / "bk", NOW)
    assert _titles(db_path) == ["Pão às 18h"]
