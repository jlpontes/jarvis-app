"""O registro do que mudou no Jarvis: quando, por onde e o quê. Só cresce, e serve para conferir.

Quem escreve é o `ModuleRegistry.dispatch`, então toda ação passa por aqui. Apagar a conversa não
apaga o registro.
"""

import sqlite3
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel

from jarvis.core.database import Database

KEPT = timedelta(days=365)
MAX_SUMMARY = 300

# NUNCA editar uma versão publicada: criar a próxima.
V1 = """
CREATE TABLE activity_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,
    source  TEXT NOT NULL,
    module  TEXT NOT NULL,
    action  TEXT NOT NULL,
    summary TEXT NOT NULL
);
"""


class Source(StrEnum):
    """Por onde o pedido chegou."""

    screen = "screen"
    chat = "chat"
    terminal = "terminal"
    shortcut = "shortcut"  # Atalhos e outros programas, com o token
    auto = "auto"  # o próprio Jarvis, em segundo plano


class Activity(BaseModel):
    id: int
    at: datetime
    source: Source
    module: str
    action: str
    summary: str


def init(db: Database, now: datetime | None = None) -> None:
    db.migrate("atividade", 1, V1)
    oldest = (now or datetime.now(UTC)) - KEPT
    with db.transaction():
        db.execute("DELETE FROM activity_log WHERE at < ?", (_stamp(oldest),))


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def record(
    db: Database, now: datetime, source: Source, module: str, action: str, summary: str
) -> None:
    db.execute(
        "INSERT INTO activity_log (at, source, module, action, summary) VALUES (?, ?, ?, ?, ?)",
        (_stamp(now), source, module, action, summary[:MAX_SUMMARY]),
    )


def _activity(row: sqlite3.Row) -> Activity:
    return Activity(
        id=row["id"],
        at=datetime.fromisoformat(row["at"]),
        source=Source(row["source"]),
        module=row["module"],
        action=row["action"],
        summary=row["summary"],
    )


def latest(
    db: Database, limit: int, before: int | None = None, source: Source | None = None
) -> list[Activity]:
    """Do mais novo para o mais antigo; `before` = continua a partir deste id."""
    rows = db.query(
        "SELECT * FROM activity_log WHERE (? IS NULL OR id < ?) AND (? IS NULL OR source = ?)"
        " ORDER BY id DESC LIMIT ?",
        (before, before, source, source, limit),
    )
    return [_activity(row) for row in rows]
