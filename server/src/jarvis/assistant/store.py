"""Conversa e propostas no SQLite. Todo o SQL do assistente mora aqui."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from jarvis.assistant.llm import Message
from jarvis.assistant.models import ActionDone, Proposal, ProposalStatus, Turn
from jarvis.core.command import Command
from jarvis.core.database import Database

# NUNCA editar uma versão publicada: criar a próxima.
V1 = """
CREATE TABLE assistant_turns (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_text  TEXT NOT NULL,
    reply      TEXT NOT NULL DEFAULT '',
    actions    TEXT NOT NULL DEFAULT '[]',
    trace      TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE assistant_proposals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id    INTEGER NOT NULL REFERENCES assistant_turns (id) ON DELETE CASCADE,
    module     TEXT NOT NULL,
    action     TEXT NOT NULL,
    args       TEXT NOT NULL,
    title      TEXT NOT NULL,
    target     TEXT,
    changes    TEXT NOT NULL DEFAULT '[]',
    status     TEXT NOT NULL DEFAULT 'pending',
    result     TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE INDEX assistant_proposals_turn ON assistant_proposals (turn_id);
"""

ALL = [V1]
PROPOSAL_LIFETIME = timedelta(hours=24)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _proposal(row: sqlite3.Row) -> Proposal:
    return Proposal(
        id=row["id"],
        module=row["module"],
        action=row["action"],
        title=row["title"],
        target=row["target"],
        changes=json.loads(row["changes"]),
        status=ProposalStatus(row["status"]),
        result=row["result"],
    )


class ConversationStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def init(db: Database) -> None:
        for version, sql in enumerate(ALL, start=1):
            db.migrate("assistente", version, sql)

    # --- Turnos ---

    def start_turn(self, user_text: str, now: datetime) -> int:
        with self._db.transaction():
            cursor = self._db.execute(
                "INSERT INTO assistant_turns (user_text, created_at) VALUES (?, ?)",
                (user_text, _stamp(now)),
            )
        return int(cursor.lastrowid or 0)

    def finish_turn(
        self, turn_id: int, reply: str, actions: list[ActionDone], trace: list[Message]
    ) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_turns SET reply = ?, actions = ?, trace = ? WHERE id = ?",
                (
                    reply,
                    json.dumps([a.model_dump() for a in actions], ensure_ascii=False),
                    json.dumps(trace, ensure_ascii=False),
                    turn_id,
                ),
            )

    def drop_turn(self, turn_id: int) -> None:
        with self._db.transaction():
            self._db.execute("DELETE FROM assistant_turns WHERE id = ?", (turn_id,))

    def clear(self) -> None:
        with self._db.transaction():
            self._db.execute("DELETE FROM assistant_turns")

    def _turn(self, row: sqlite3.Row) -> Turn:
        proposals = self._db.query(
            "SELECT * FROM assistant_proposals WHERE turn_id = ? ORDER BY id", (row["id"],)
        )
        return Turn(
            id=row["id"],
            user_text=row["user_text"],
            reply=row["reply"],
            actions=json.loads(row["actions"]),
            proposals=[_proposal(p) for p in proposals],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def turn(self, turn_id: int) -> Turn | None:
        row = self._db.query_one("SELECT * FROM assistant_turns WHERE id = ?", (turn_id,))
        return self._turn(row) if row is not None else None

    def recent(self, limit: int) -> list[Turn]:
        """Os últimos turnos terminados, do mais antigo para o mais novo."""
        rows = self._db.query(
            "SELECT * FROM assistant_turns WHERE reply <> '' ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [self._turn(row) for row in reversed(rows)]

    def trace(self, turn_id: int) -> list[Message]:
        row = self._db.query_one("SELECT trace FROM assistant_turns WHERE id = ?", (turn_id,))
        return json.loads(row["trace"]) if row is not None else []

    # --- Propostas ---

    def propose(
        self,
        turn_id: int,
        cmd: Command,
        title: str,
        target: str | None,
        changes: list[str],
        now: datetime,
    ) -> int:
        with self._db.transaction():
            cursor = self._db.execute(
                "INSERT INTO assistant_proposals"
                " (turn_id, module, action, args, title, target, changes, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    turn_id,
                    cmd.module,
                    cmd.action,
                    json.dumps(cmd.args, ensure_ascii=False),
                    title,
                    target,
                    json.dumps(changes, ensure_ascii=False),
                    _stamp(now),
                ),
            )
        return int(cursor.lastrowid or 0)

    def expire(self, now: datetime) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_proposals SET status = 'expired'"
                " WHERE status = 'pending' AND created_at < ?",
                (_stamp(now - PROPOSAL_LIFETIME),),
            )

    def asked_at(self, proposal_id: int) -> datetime:
        row = self._db.query_one(
            "SELECT created_at FROM assistant_proposals WHERE id = ?", (proposal_id,)
        )
        assert row is not None
        return datetime.fromisoformat(row["created_at"])

    def claim(self, proposal_id: int, status: ProposalStatus, now: datetime) -> bool:
        """Tira a proposta da fila. Só um pedido consegue: dois toques não executam duas vezes."""
        with self._db.transaction():
            cursor = self._db.execute(
                "UPDATE assistant_proposals SET status = ?, decided_at = ?"
                " WHERE id = ? AND status = 'pending'",
                (status, _stamp(now), proposal_id),
            )
        return cursor.rowcount == 1

    def set_result(self, proposal_id: int, status: ProposalStatus, result: str) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_proposals SET status = ?, result = ? WHERE id = ?",
                (status, result, proposal_id),
            )

    def proposal(self, proposal_id: int) -> tuple[Proposal, int, Command] | None:
        """A proposta, o turno dela e o comando que ela executa."""
        row: Any = self._db.query_one(
            "SELECT * FROM assistant_proposals WHERE id = ?", (proposal_id,)
        )
        if row is None:
            return None
        cmd = Command(module=row["module"], action=row["action"], args=json.loads(row["args"]))
        return _proposal(row), int(row["turn_id"]), cmd
