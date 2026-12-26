"""Todo o SQL da agenda mora aqui."""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from jarvis.core.database import Database, has_words
from jarvis.modules.agenda.models import Event, Feed
from jarvis.modules.tasks.repository import to_db_timestamp


@dataclass(frozen=True)
class EventRow:
    """O compromisso como foi criado, antes de abrir as repetições."""

    id: int
    title: str
    date: date
    start_time: str | None
    end_time: str | None
    place: str | None
    weekly: bool
    until: date | None
    yearly: bool = False


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _row(row: sqlite3.Row) -> EventRow:
    return EventRow(
        id=row["id"],
        title=row["title"],
        date=date.fromisoformat(row["date"]),
        start_time=row["start_time"],
        end_time=row["end_time"],
        place=row["place"],
        weekly=bool(row["weekly"]),
        until=_day(row["until"]),
        yearly=bool(row["yearly"]),
    )


class AgendaRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def find(self, event_id: int) -> EventRow | None:
        row = self._db.query_one("SELECT * FROM agenda_events WHERE id = ?", (event_id,))
        return _row(row) if row is not None else None

    def own(self, start: date, end: date) -> list[EventRow]:
        """Os que podem acontecer entre os dois dias."""
        rows = self._db.query(
            "SELECT * FROM agenda_events WHERE date <= ?"
            " AND (date >= ? OR yearly = 1 OR (weekly = 1 AND (until IS NULL OR until >= ?)))",
            (end.isoformat(), start.isoformat(), start.isoformat()),
        )
        return [_row(row) for row in rows]

    def search_own(self, words: Sequence[str]) -> list[EventRow]:
        text = "title || ' ' || COALESCE(place, '')"
        rows = self._db.query(
            f"SELECT * FROM agenda_events WHERE {has_words(text, words)}", tuple(words)
        )
        return [_row(row) for row in rows]

    def save(self, event: EventRow) -> int:
        """Com id 0, cria."""
        fields = (
            event.title,
            event.date.isoformat(),
            event.start_time,
            event.end_time,
            event.place,
            int(event.weekly),
            event.until.isoformat() if event.until else None,
            int(event.yearly),
        )
        if event.id:
            self._db.execute(
                "UPDATE agenda_events SET title = ?, date = ?, start_time = ?, end_time = ?,"
                " place = ?, weekly = ?, until = ?, yearly = ? WHERE id = ?",
                (*fields, event.id),
            )
            return event.id
        cursor = self._db.execute(
            "INSERT INTO agenda_events"
            " (title, date, start_time, end_time, place, weekly, until, yearly)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            fields,
        )
        return int(cursor.lastrowid or 0)

    def skips(self, start: date, end: date) -> set[tuple[int, date]]:
        rows = self._db.query(
            "SELECT event_id, date FROM agenda_skips WHERE date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        )
        return {(row["event_id"], date.fromisoformat(row["date"])) for row in rows}

    def set_skip(self, event_id: int, day: date, skipped: bool) -> None:
        sql = (
            "INSERT OR IGNORE INTO agenda_skips (event_id, date) VALUES (?, ?)"
            if skipped
            else "DELETE FROM agenda_skips WHERE event_id = ? AND date = ?"
        )
        self._db.execute(sql, (event_id, day.isoformat()))

    def weekly(self) -> list[EventRow]:
        rows = self._db.query("SELECT * FROM agenda_events WHERE weekly = 1 ORDER BY id")
        return [_row(row) for row in rows]

    def absences(self) -> set[tuple[int, date]]:
        rows = self._db.query("SELECT event_id, date FROM agenda_absences")
        return {(row["event_id"], date.fromisoformat(row["date"])) for row in rows}

    def set_absence(self, event_id: int, day: date, missed: bool) -> None:
        sql = (
            "INSERT OR IGNORE INTO agenda_absences (event_id, date) VALUES (?, ?)"
            if missed
            else "DELETE FROM agenda_absences WHERE event_id = ? AND date = ?"
        )
        self._db.execute(sql, (event_id, day.isoformat()))

    def remove(self, event_id: int) -> None:
        self._db.execute("DELETE FROM agenda_events WHERE id = ?", (event_id,))

    # --- Calendários assinados ---

    def external(self, start: date, end: date) -> list[Event]:
        rows = self._db.query(
            "SELECT * FROM agenda_external WHERE date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        )
        return [
            Event(
                key=row["uid"],
                id=None,
                title=row["title"],
                date=date.fromisoformat(row["date"]),
                start_time=row["start_time"],
                end_time=row["end_time"],
                place=row["place"],
                weekly=False,
                until=None,
                source=row["feed"],
            )
            for row in rows
        ]

    def replace_feed(self, name: str, events: list[Event], now: datetime) -> None:
        self._db.execute("DELETE FROM agenda_external WHERE feed = ?", (name,))
        for e in events:
            self._db.execute(
                "INSERT INTO agenda_external (feed, uid, title, date, start_time, end_time, place)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, e.key, e.title, e.date.isoformat(), e.start_time, e.end_time, e.place),
            )
        self._db.execute(
            "INSERT INTO agenda_feeds (name, fetched_at, error) VALUES (?, ?, NULL)"
            " ON CONFLICT (name) DO UPDATE SET fetched_at = excluded.fetched_at, error = NULL",
            (name, to_db_timestamp(now)),
        )

    def feed_failed(self, name: str, error: str) -> None:
        """Os eventos da última busca que deu certo continuam valendo."""
        self._db.execute(
            "INSERT INTO agenda_feeds (name, error) VALUES (?, ?)"
            " ON CONFLICT (name) DO UPDATE SET error = excluded.error",
            (name, error),
        )

    def keep_feeds(self, names: list[str]) -> None:
        """Esquece os calendários que saíram da configuração."""
        for feed in self.feeds():
            if feed.name not in names:
                self._db.execute("DELETE FROM agenda_external WHERE feed = ?", (feed.name,))
                self._db.execute("DELETE FROM agenda_feeds WHERE name = ?", (feed.name,))

    def feeds(self) -> list[Feed]:
        return [
            Feed(
                name=row["name"],
                fetched_at=datetime.fromisoformat(row["fetched_at"]) if row["fetched_at"] else None,
                error=row["error"],
            )
            for row in self._db.query("SELECT * FROM agenda_feeds ORDER BY name")
        ]
