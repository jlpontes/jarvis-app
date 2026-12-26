"""Todo o SQL do foco mora aqui."""

import sqlite3
from datetime import datetime

from jarvis.core.database import Database
from jarvis.modules.focus.models import Focus
from jarvis.modules.tasks.repository import to_db_timestamp


def _focus(row: sqlite3.Row) -> Focus:
    return Focus(
        id=row["id"],
        title=row["title"],
        habit_id=row["habit_id"],
        minutes=row["minutes"],
        started_at=datetime.fromisoformat(row["started_at"]),
        ends_at=datetime.fromisoformat(row["ends_at"]),
        done=row["done"],
    )


class FocusRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def running(self) -> Focus | None:
        row = self._db.query_one("SELECT * FROM focus_sessions WHERE ended_at IS NULL")
        return _focus(row) if row is not None else None

    def start(self, focus: Focus) -> Focus:
        cursor = self._db.execute(
            "INSERT INTO focus_sessions (title, habit_id, minutes, started_at, ends_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                focus.title,
                focus.habit_id,
                focus.minutes,
                to_db_timestamp(focus.started_at),
                to_db_timestamp(focus.ends_at),
            ),
        )
        return focus.model_copy(update={"id": int(cursor.lastrowid or 0)})

    def end(self, focus_id: int, at: datetime, done: int, alone: bool) -> bool:
        """False: outra tela, ou o próprio relógio, terminou antes."""
        cursor = self._db.execute(
            "UPDATE focus_sessions SET ended_at = ?, done = ?, alone = ?"
            " WHERE id = ? AND ended_at IS NULL",
            (to_db_timestamp(at), done, int(alone), focus_id),
        )
        return cursor.rowcount > 0

    def discard(self, focus_id: int) -> None:
        self._db.execute("DELETE FROM focus_sessions WHERE id = ?", (focus_id,))

    def ended_alone(self, since: datetime) -> list[Focus]:
        rows = self._db.query(
            "SELECT * FROM focus_sessions WHERE alone = 1 AND ended_at >= ? ORDER BY id",
            (to_db_timestamp(since),),
        )
        return [_focus(row) for row in rows]
