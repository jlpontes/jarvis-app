"""Todo o SQL do módulo de revisão mora aqui."""

import sqlite3
from collections.abc import Sequence
from datetime import date, datetime

from jarvis.core.database import Database, has_words
from jarvis.modules.review.models import DayNote, PastReview
from jarvis.modules.tasks.repository import to_db_timestamp


def _review(row: sqlite3.Row) -> PastReview:
    return PastReview(
        week=date.fromisoformat(row["week"]),
        learned=row["learned"],
        focus=row["focus"],
        done_at=datetime.fromisoformat(row["done_at"]),
    )


class ReviewRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def notes(self, start: date, end: date) -> list[DayNote]:
        rows = self._db.query(
            "SELECT date, text FROM review_days WHERE date BETWEEN ? AND ? ORDER BY date",
            (start.isoformat(), end.isoformat()),
        )
        return [DayNote(date=date.fromisoformat(r["date"]), text=r["text"]) for r in rows]

    def search_notes(self, words: Sequence[str], limit: int) -> list[DayNote]:
        rows = self._db.query(
            f"SELECT date, text FROM review_days WHERE {has_words('text', words)}"
            " ORDER BY date DESC LIMIT ?",
            (*words, limit),
        )
        return [DayNote(date=date.fromisoformat(r["date"]), text=r["text"]) for r in rows]

    def search_reviews(self, words: Sequence[str], limit: int) -> list[PastReview]:
        text = "COALESCE(learned, '') || ' ' || COALESCE(focus, '')"
        rows = self._db.query(
            f"SELECT * FROM review_weeks WHERE {has_words(text, words)} ORDER BY week DESC LIMIT ?",
            (*words, limit),
        )
        return [_review(row) for row in rows]

    def note(self, day: date) -> str | None:
        found = self.notes(day, day)
        return found[0].text if found else None

    def set_note(self, day: date, text: str | None, now: datetime) -> None:
        if text is None:
            self._db.execute("DELETE FROM review_days WHERE date = ?", (day.isoformat(),))
            return
        self._db.execute(
            "INSERT INTO review_days (date, text, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT (date) DO UPDATE SET text = excluded.text,"
            " updated_at = excluded.updated_at",
            (day.isoformat(), text, to_db_timestamp(now)),
        )

    def review(self, week: date) -> PastReview | None:
        row = self._db.query_one("SELECT * FROM review_weeks WHERE week = ?", (week.isoformat(),))
        return _review(row) if row is not None else None

    def save_review(
        self, week: date, learned: str | None, focus: str | None, now: datetime
    ) -> None:
        self._db.execute(
            "INSERT INTO review_weeks (week, learned, focus, done_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (week) DO UPDATE SET learned = excluded.learned, focus = excluded.focus",
            (week.isoformat(), learned, focus, to_db_timestamp(now)),
        )

    def history(self, limit: int) -> list[PastReview]:
        rows = self._db.query("SELECT * FROM review_weeks ORDER BY week DESC LIMIT ?", (limit,))
        return [_review(row) for row in rows]
