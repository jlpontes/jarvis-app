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
            "SELECT key FROM suggestion_answers WHERE until IS NULL OR until > ?",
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

    def answered(self, key: str) -> tuple[str, str | None, datetime] | None:
        """(resposta, comandos que desfazem, quando)."""
        row = self._db.query_one(
            "SELECT answer, undo, answered_at FROM suggestion_answers WHERE key = ?", (key,)
        )
        if row is None:
            return None
        return row["answer"], row["undo"], datetime.fromisoformat(row["answered_at"])

    def forget(self, key: str) -> None:
        self._db.execute("DELETE FROM suggestion_answers WHERE key = ?", (key,))
