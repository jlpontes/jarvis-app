"""Todo o SQL da memória mora aqui."""

import sqlite3
from collections.abc import Sequence
from datetime import date

from jarvis.core.database import Database, has_words
from jarvis.core.text import plain
from jarvis.modules.memory.models import Fact


def _fact(row: sqlite3.Row) -> Fact:
    return Fact(id=row["id"], text=row["text"], date=date.fromisoformat(row["date"]))


class MemoryRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def find(self, fact_id: int) -> Fact | None:
        row = self._db.query_one("SELECT * FROM memory_facts WHERE id = ?", (fact_id,))
        return _fact(row) if row is not None else None

    def same(self, text: str) -> Fact | None:
        """O mesmo fato, ainda que escrito sem acento. "Avó" e "avô" são pessoas diferentes."""
        rows = self._db.query("SELECT * FROM memory_facts WHERE search = ?", (plain(text),))
        words = text.lower().split()
        for fact in map(_fact, rows):
            pairs = zip(fact.text.lower().split(), words, strict=True)
            if all(a == b or plain(a) in (a, b) for a, b in pairs):
                return fact
        return None

    def add(self, text: str, today: date) -> Fact:
        cursor = self._db.execute(
            "INSERT INTO memory_facts (text, search, date) VALUES (?, ?, ?)",
            (text, plain(text), today.isoformat()),
        )
        return Fact(id=int(cursor.lastrowid or 0), text=text, date=today)

    def change(self, fact: Fact) -> None:
        self._db.execute(
            "UPDATE memory_facts SET text = ?, search = ?, date = ? WHERE id = ?",
            (fact.text, plain(fact.text), fact.date.isoformat(), fact.id),
        )

    def remove(self, fact_id: int) -> None:
        self._db.execute("DELETE FROM memory_facts WHERE id = ?", (fact_id,))

    def all(self) -> list[Fact]:
        """O mais novo primeiro."""
        rows = self._db.query("SELECT * FROM memory_facts ORDER BY date DESC, id DESC")
        return [_fact(row) for row in rows]

    def containing(self, words: Sequence[str], limit: int) -> list[Fact]:
        rows = self._db.query(
            f"SELECT * FROM memory_facts WHERE {has_words('search', words)}"
            " ORDER BY date DESC, id DESC LIMIT ?",
            (*words, limit),
        )
        return [_fact(row) for row in rows]
