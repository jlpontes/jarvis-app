"""Todo o SQL das sugestões mora aqui."""

from datetime import date, datetime

from jarvis.core.database import Database
from jarvis.modules.tasks.repository import to_db_timestamp


class SuggestionRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def silenced(self, today: date) -> set[str]:
        """As que já foram respondidas e ainda não podem voltar."""
        rows = self._db.query(
            "SELECT key FROM suggestion_answers WHERE answer <> 'later' OR until > ?",
            (today.isoformat(),),
        )
        return {row["key"] for row in rows}

    def answer(
        self,
        key: str,
        answer: str,
        now: datetime,
        *,
        until: date | None = None,
        undo: str | None = None,
    ) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO suggestion_answers (key, answer, until, undo, answered_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (key, answer, until.isoformat() if until else None, undo, to_db_timestamp(now)),
        )

    def undo_of(self, key: str) -> str | None:
        row = self._db.query_one(
            "SELECT undo FROM suggestion_answers WHERE key = ? AND answer = 'accepted'", (key,)
        )
        return row["undo"] if row is not None else None
