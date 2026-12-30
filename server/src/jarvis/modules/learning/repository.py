"""Todo o SQL do diário de aprendizado mora aqui."""

import sqlite3
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime

from jarvis.core.database import Database, has_words
from jarvis.core.text import plain
from jarvis.modules.learning.models import Note, NoteKind
from jarvis.modules.tasks.repository import to_db_timestamp


def _note(row: sqlite3.Row) -> Note:
    return Note(
        id=row["id"],
        kind=NoteKind(row["kind"]),
        title=row["title"],
        body=row["body"],
        tags=row["tags"].split(",") if row["tags"] else [],
        date=date.fromisoformat(row["date"]),
        next_recall=date.fromisoformat(row["next_recall"]) if row["next_recall"] else None,
    )


class LearningRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def find(self, note_id: int) -> Note | None:
        row = self._db.query_one("SELECT * FROM learning_notes WHERE id = ?", (note_id,))
        return _note(row) if row is not None else None

    def save(self, note: Note, now: datetime) -> int:
        """Com id 0, cria. Editar não mexe na data nem no degrau das revisões."""
        tags = ",".join(note.tags)
        search = plain(f"{note.title} {tags} {note.body}")
        recall = note.next_recall.isoformat() if note.next_recall else None
        fields = (note.kind, note.title, note.body, tags, search, to_db_timestamp(now), recall)
        if note.id:
            self._db.execute(
                "UPDATE learning_notes SET kind = ?, title = ?, body = ?, tags = ?, search = ?,"
                " updated_at = ?, next_recall = ? WHERE id = ?",
                (*fields, note.id),
            )
            return note.id
        cursor = self._db.execute(
            "INSERT INTO learning_notes"
            " (kind, title, body, tags, search, updated_at, next_recall, date)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (*fields, note.date.isoformat()),
        )
        return int(cursor.lastrowid or 0)

    def remove(self, note_id: int) -> None:
        self._db.execute("DELETE FROM learning_notes WHERE id = ?", (note_id,))

    def search(self, words: list[str], tag: str | None, limit: int) -> list[Note]:
        """As que têm mais das palavras primeiro; empate, a mais nova."""
        # instr, e não LIKE: "100%" é texto, não curinga.
        score = " + ".join("(instr(search, ?) > 0)" for _ in words) or "1"
        rows = self._db.query(
            f"SELECT *, ({score}) AS score FROM learning_notes"
            " WHERE score > 0 AND (? IS NULL OR instr(',' || tags || ',', ',' || ? || ',') > 0)"
            " ORDER BY score DESC, date DESC, id DESC LIMIT ?",
            (*words, tag, tag, limit),
        )
        return [_note(row) for row in rows]

    def containing(self, words: Sequence[str], limit: int) -> list[Note]:
        """As que têm todas as palavras, da mais nova."""
        rows = self._db.query(
            f"SELECT * FROM learning_notes WHERE {has_words('search', words)}"
            " ORDER BY date DESC, id DESC LIMIT ?",
            (*words, limit),
        )
        return [_note(row) for row in rows]

    def between(self, start: date, end: date) -> list[Note]:
        rows = self._db.query(
            "SELECT * FROM learning_notes WHERE date BETWEEN ? AND ? ORDER BY date, id",
            (start.isoformat(), end.isoformat()),
        )
        return [_note(row) for row in rows]

    def days(self) -> list[date]:
        """O dia de cada anotação."""
        rows = self._db.query("SELECT date FROM learning_notes ORDER BY date")
        return [date.fromisoformat(row["date"]) for row in rows]

    def tags(self) -> list[str]:
        rows = self._db.query("SELECT tags FROM learning_notes WHERE tags <> ''")
        counts = Counter(tag for row in rows for tag in row["tags"].split(","))
        return [tag for tag, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]

    def total(self) -> int:
        row = self._db.query_one("SELECT COUNT(*) FROM learning_notes")
        return int(row[0]) if row is not None else 0

    def to_recall(self, today: date) -> Note | None:
        """A que espera há mais tempo. Uma por vez: é um lembrete, não uma prova."""
        row = self._db.query_one(
            "SELECT * FROM learning_notes WHERE next_recall <= ? ORDER BY next_recall, id LIMIT 1",
            (today.isoformat(),),
        )
        return _note(row) if row is not None else None

    def step(self, note_id: int) -> int:
        row = self._db.query_one("SELECT step FROM learning_notes WHERE id = ?", (note_id,))
        return int(row[0]) if row is not None else 0

    def set_step(self, note_id: int, step: int, next_recall: date | None) -> None:
        self._db.execute(
            "UPDATE learning_notes SET step = ?, next_recall = ? WHERE id = ?",
            (step, next_recall.isoformat() if next_recall else None, note_id),
        )

    def recalled_on(self, today: date) -> bool:
        """Alguma nota já foi relembrada hoje?"""
        row = self._db.query_one(
            "SELECT 1 FROM learning_settings WHERE last_recall = ?", (today.isoformat(),)
        )
        return row is not None

    def mark_recalled(self, today: date) -> None:
        self._db.execute("UPDATE learning_settings SET last_recall = ?", (today.isoformat(),))
