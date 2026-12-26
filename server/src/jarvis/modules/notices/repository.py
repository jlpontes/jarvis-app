"""Todo o SQL do módulo de avisos mora aqui."""

import sqlite3
from datetime import datetime

from jarvis.core.database import Database
from jarvis.modules.notices.models import Notice, NoticeSettings
from jarvis.modules.tasks.repository import to_db_timestamp

_COLUMNS = "id, title, text, created_at, sent_at"


def _from_row(row: sqlite3.Row) -> Notice:
    return Notice(
        id=row["id"],
        title=row["title"],
        text=row["text"],
        created_at=datetime.fromisoformat(row["created_at"]),
        sent_at=datetime.fromisoformat(row["sent_at"]) if row["sent_at"] else None,
    )


class NoticeRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, key: str, title: str, text: str, now: datetime) -> bool:
        """False se esse aviso já existia."""
        cursor = self._db.execute(
            "INSERT OR IGNORE INTO notices (key, title, text, created_at) VALUES (?, ?, ?, ?)",
            (key, title, text, to_db_timestamp(now)),
        )
        return cursor.rowcount > 0

    def exists(self, key: str) -> bool:
        return self._db.query_one("SELECT 1 FROM notices WHERE key = ?", (key,)) is not None

    def unsent(self, since: datetime, max_attempts: int) -> list[Notice]:
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM notices"
            " WHERE sent_at IS NULL AND attempts < ? AND created_at >= ? ORDER BY id",
            (max_attempts, to_db_timestamp(since)),
        )
        return [_from_row(row) for row in rows]

    def count_attempt(self, notice_id: int) -> None:
        self._db.execute("UPDATE notices SET attempts = attempts + 1 WHERE id = ?", (notice_id,))

    def mark_sent(self, notice_id: int, now: datetime) -> None:
        self._db.execute(
            "UPDATE notices SET sent_at = ? WHERE id = ?", (to_db_timestamp(now), notice_id)
        )

    def recent(self, limit: int) -> list[Notice]:
        rows = self._db.query(f"SELECT {_COLUMNS} FROM notices ORDER BY id DESC LIMIT ?", (limit,))
        return [_from_row(row) for row in rows]

    def forget_before(self, moment: datetime) -> None:
        self._db.execute("DELETE FROM notices WHERE created_at < ?", (to_db_timestamp(moment),))

    def settings(self) -> NoticeSettings:
        row = self._db.query_one("SELECT * FROM notice_settings WHERE id = 1")
        assert row is not None  # criada na migration
        return NoticeSettings(
            summary_time=row["summary_time"],
            evening_time=row["evening_time"],
            review_time=row["review_time"],
        )

    def save_settings(self, settings: NoticeSettings) -> None:
        self._db.execute(
            "UPDATE notice_settings SET summary_time = ?, evening_time = ?, review_time = ?"
            " WHERE id = 1",
            (settings.summary_time, settings.evening_time, settings.review_time),
        )
