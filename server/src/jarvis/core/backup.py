"""Backup e restauração do banco SQLite usando a API de backup do próprio SQLite.

Copiar o arquivo `jarvis.db` com `cp` enquanto a API está rodando pode pegar o banco no meio de
uma escrita (e esquece o que ainda está no `-wal`). A API de backup (`Connection.backup`) copia
página por página de forma consistente, mesmo com o banco em uso.
"""

import os
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from jarvis.core import sealed
from jarvis.core.errors import JarvisError

DAILY_PREFIX = "jarvis-"
PRE_RESTORE_PREFIX = "pre-restore-"
SUFFIX = ".db"
SEALED_SUFFIX = ".jarvis"  # a cópia cifrada, para guardar fora deste computador
DEFAULT_KEEP = 14


@dataclass(frozen=True)
class BackupResult:
    path: Path
    removed: list[Path]


def _stamp(now: datetime) -> str:
    return now.strftime("%Y-%m-%d-%H%M%S")


def _check_integrity(path: Path) -> None:
    """Falha se o arquivo não for um banco SQLite íntegro do Jarvis."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            result = conn.execute("PRAGMA integrity_check").fetchone()
            has_schema = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise JarvisError(f"{path.name} não é um banco SQLite válido ({exc}).") from exc
    if result is None or result[0] != "ok":
        raise JarvisError(f"{path.name} falhou na verificação de integridade.")
    if has_schema is None:
        raise JarvisError(f"{path.name} não parece ser um banco do Jarvis.")


def _copy(source: Path, dest: Path, *, standalone: bool) -> None:
    """Copia `source` para `dest` com a API de backup do SQLite.

    A cópia herda o cabeçalho do original, inclusive o modo WAL. `standalone=True` (arquivo de
    backup) volta o journal para o modo comum: o backup vira um arquivo único, sem `-wal`/`-shm`.
    """
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(dest)
        try:
            src.backup(dst)
            if standalone:
                dst.execute("PRAGMA journal_mode = DELETE")
        finally:
            dst.close()
    finally:
        src.close()


def list_backups(backup_dir: Path, prefix: str = DAILY_PREFIX, suffix: str = SUFFIX) -> list[Path]:
    """Backups com o prefixo dado, do mais antigo para o mais novo (o nome tem a data)."""
    if not backup_dir.is_dir():
        return []
    return sorted(backup_dir.glob(f"{prefix}*{suffix}"))


def has_backup_for(backup_dir: Path, day: date, suffix: str = SUFFIX) -> bool:
    start = f"{DAILY_PREFIX}{day.isoformat()}-"
    return any(p.name.startswith(start) for p in list_backups(backup_dir, suffix=suffix))


def _worth_keeping(backups: list[Path], keep: int) -> set[Path]:
    """Os `keep` mais novos, o último de cada um dos `keep` dias mais novos e o de cada mês.

    Só "os mais novos" não basta: cada instalação grava um, e um dia de muitas atualizações
    apagaria as semanas anteriores.
    """
    if not backups:
        return set()
    start = len(DAILY_PREFIX)
    by_day = {path.name[start : start + 10]: path for path in backups}  # o último do dia vence
    by_month = {path.name[start : start + 7]: path for path in backups}
    return {*backups[-keep:], *list(by_day.values())[-keep:], *by_month.values()}


def _remove_old(backup_dir: Path, keep: int, suffix: str = SUFFIX) -> list[Path]:
    existing = list_backups(backup_dir, suffix=suffix)
    kept = _worth_keeping(existing, keep)
    removed = [old for old in existing if old not in kept]
    for old in removed:
        old.unlink()
    return removed


def backup(
    db_path: Path,
    backup_dir: Path,
    now: datetime,
    keep: int = DEFAULT_KEEP,
    prefix: str = DAILY_PREFIX,
) -> BackupResult:
    """Grava um backup consistente em `backup_dir` e apaga os que não valem mais (`_worth_keeping`).

    O arquivo é escrito com um nome temporário e só ganha o nome final depois de passar na
    verificação de integridade: um backup pela metade nunca parece um backup bom.
    """
    if not db_path.is_file():
        raise JarvisError(f"Banco não encontrado: {db_path}")
    if keep < 1:
        raise JarvisError("É preciso manter pelo menos 1 backup.")
    backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    final = backup_dir / f"{prefix}{_stamp(now)}{SUFFIX}"
    partial = final.with_name(final.name + ".partial")
    partial.unlink(missing_ok=True)
    partial.touch(mode=0o600)  # dados pessoais: só o dono lê
    try:
        _copy(db_path, partial, standalone=True)
        _check_integrity(partial)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    partial.replace(final)

    removed = _remove_old(backup_dir, keep) if prefix == DAILY_PREFIX else []
    return BackupResult(path=final, removed=removed)


def sealed_name(now: datetime) -> str:
    return f"{DAILY_PREFIX}{_stamp(now)}{SEALED_SUFFIX}"


def sealed_copy(db_path: Path, passphrase: str) -> bytes:
    """O banco inteiro, cifrado com a senha: serve para guardar em qualquer lugar."""
    sealed.check_passphrase(passphrase)
    if not db_path.is_file():
        raise JarvisError(f"Banco não encontrado: {db_path}")
    # A versão legível só existe por um instante, ao lado do próprio banco.
    with TemporaryDirectory(dir=db_path.parent, prefix="copia-") as folder:
        plain = Path(folder) / f"copia{SUFFIX}"
        _copy(db_path, plain, standalone=True)
        _check_integrity(plain)
        return sealed.seal(plain.read_bytes(), passphrase)


def save_sealed(
    db_path: Path, copy_dir: Path, passphrase: str, now: datetime, keep: int = DEFAULT_KEEP
) -> BackupResult:
    """Grava a cópia cifrada em `copy_dir`, com a mesma regra dos backups para as antigas.

    A pasta precisa existir. Criá-la esconderia um problema: com o disco externo desligado, a cópia
    ficaria neste computador mesmo, e a pessoa acharia que está protegida.
    """
    if not copy_dir.is_dir():
        raise JarvisError(f"A pasta da cópia não está disponível: {copy_dir}")
    if keep < 1:
        raise JarvisError("É preciso manter pelo menos 1 backup.")
    blob = sealed_copy(db_path, passphrase)
    final = copy_dir / sealed_name(now)
    partial = final.with_name(final.name + ".partial")
    try:
        with partial.open("wb") as file:
            file.write(blob)
            file.flush()
            os.fsync(file.fileno())  # num disco externo, "gravado" pode ainda estar na memória
        sealed.unseal(partial.read_bytes(), passphrase)
        partial.replace(final)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return BackupResult(path=final, removed=_remove_old(copy_dir, keep, SEALED_SUFFIX))


def is_sealed(source: Path) -> bool:
    if not source.is_file():
        raise JarvisError(f"Backup não encontrado: {source}")
    with source.open("rb") as file:
        return sealed.is_sealed(file.read(len(sealed.MAGIC)))


def restore_sealed(
    source: Path, passphrase: str, db_path: Path, backup_dir: Path, now: datetime
) -> Path | None:
    """Como `restore`, a partir de uma cópia cifrada. Com a senha errada, nada muda."""
    data = sealed.unseal(source.read_bytes(), passphrase)
    db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=db_path.parent, prefix="copia-") as folder:
        plain = Path(folder) / f"copia{SUFFIX}"
        plain.write_bytes(data)
        return restore(plain, db_path, backup_dir, now)


def restore(source: Path, db_path: Path, backup_dir: Path, now: datetime) -> Path | None:
    """Substitui o banco atual pelo conteúdo de `source`.

    Antes, guarda o banco atual como `pre-restore-*.db` (devolvido aqui), para dar para voltar
    atrás. Rode com a API parada: quem estiver com o banco aberto veria a troca no meio do uso.
    """
    if not source.is_file():
        raise JarvisError(f"Backup não encontrado: {source}")
    _check_integrity(source)
    safety: Path | None = None
    if db_path.is_file():
        safety = backup(db_path, backup_dir, now, prefix=PRE_RESTORE_PREFIX).path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # A cópia passa por uma conexão normal ao banco de destino, então o -wal e o -shm dele
    # continuam coerentes; não é preciso apagar nada à mão.
    _copy(source, db_path, standalone=False)
    _check_integrity(db_path)
    return safety
