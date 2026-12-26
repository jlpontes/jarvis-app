"""Todo o SQL do módulo de treino mora aqui."""

import sqlite3
from datetime import date, datetime

from jarvis.core.database import Database
from jarvis.modules.tasks.repository import to_db_timestamp
from jarvis.modules.training.models import TrainingSession


def _session(row: sqlite3.Row) -> TrainingSession:
    return TrainingSession(
        id=row["id"],
        name=row["name"],
        date=date.fromisoformat(row["date"]),
        minutes=row["minutes"],
        sets=row["sets"],
    )


def _moment(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class TrainingRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def known(self) -> dict[str, TrainingSession]:
        return {r["id"]: _session(r) for r in self._db.query("SELECT * FROM training_sessions")}

    def put_session(self, session: TrainingSession, started_at: datetime) -> None:
        self._db.execute(
            "INSERT INTO training_sessions (id, name, date, started_at, minutes, sets)"
            " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET name = excluded.name,"
            " date = excluded.date, started_at = excluded.started_at,"
            " minutes = excluded.minutes, sets = excluded.sets",
            (
                session.id,
                session.name,
                session.date.isoformat(),
                to_db_timestamp(started_at),
                session.minutes,
                session.sets,
            ),
        )

    def put_weight(self, entry_id: str, day: date, weight_g: int) -> None:
        self._db.execute(
            "INSERT INTO training_body (id, date, weight_g) VALUES (?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET date = excluded.date, weight_g = excluded.weight_g",
            (entry_id, day.isoformat(), weight_g),
        )

    def count(self) -> int:
        row = self._db.query_one("SELECT COUNT(*) FROM training_sessions")
        return int(row[0]) if row is not None else 0

    def between(self, start: date, end: date) -> list[TrainingSession]:
        rows = self._db.query(
            "SELECT * FROM training_sessions WHERE date BETWEEN ? AND ? ORDER BY started_at",
            (start.isoformat(), end.isoformat()),
        )
        return [_session(row) for row in rows]

    def recent(self, limit: int) -> list[TrainingSession]:
        rows = self._db.query(
            "SELECT * FROM training_sessions ORDER BY started_at DESC LIMIT ?", (limit,)
        )
        return [_session(row) for row in rows]

    def weight_until(self, day: date) -> tuple[date, int] | None:
        """O peso mais novo até esse dia."""
        row = self._db.query_one(
            "SELECT date, weight_g FROM training_body WHERE date <= ? ORDER BY date DESC LIMIT 1",
            (day.isoformat(),),
        )
        return (date.fromisoformat(row["date"]), row["weight_g"]) if row is not None else None

    def habit_id(self) -> int | None:
        row = self._db.query_one("SELECT habit_id FROM training_settings WHERE id = 1")
        return row["habit_id"] if row is not None else None

    def set_habit(self, habit_id: int | None) -> None:
        self._db.execute("UPDATE training_settings SET habit_id = ? WHERE id = 1", (habit_id,))

    def imported(self) -> tuple[datetime | None, datetime | None]:
        """(quando importei, quando o GymApp gerou o arquivo)."""
        row = self._db.query_one("SELECT imported_at, exported_at FROM training_settings")
        return (None, None) if row is None else (_moment(row[0]), _moment(row[1]))

    def set_imported(self, now: datetime, exported: datetime | None) -> None:
        self._db.execute(
            "UPDATE training_settings SET imported_at = ?,"
            # Um backup antigo, trazido depois, não faz os dados parecerem mais velhos.
            " exported_at = CASE WHEN ? > COALESCE(exported_at, '') THEN ? ELSE exported_at END"
            " WHERE id = 1",
            (to_db_timestamp(now), *[to_db_timestamp(exported) if exported else None] * 2),
        )
