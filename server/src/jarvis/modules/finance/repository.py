"""Todo o SQL do módulo de finanças mora aqui."""

import sqlite3
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from jarvis.core.database import Database, has_words
from jarvis.modules.finance.models import CategoryTotal, Kind, Transaction

_COLUMNS = "id, kind, amount_cents, description, category, date, created_at"


def _from_row(row: sqlite3.Row) -> Transaction:
    return Transaction(
        id=row["id"],
        kind=Kind(row["kind"]),
        amount_cents=row["amount_cents"],
        description=row["description"],
        category=row["category"],
        date=date.fromisoformat(row["date"]),
        created_at=datetime.fromisoformat(row["created_at"]),
    )


class TransactionRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def add(
        self,
        kind: Kind,
        amount_cents: int,
        description: str,
        category: str,
        day: date,
        now: datetime,
    ) -> Transaction:
        with self._db.transaction():
            cursor = self._db.execute(
                "INSERT INTO transactions"
                " (kind, amount_cents, description, category, date, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    kind,
                    amount_cents,
                    description,
                    category,
                    day.isoformat(),
                    now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                ),
            )
        created = self.find(int(cursor.lastrowid or 0))
        assert created is not None
        return created

    def find(self, transaction_id: int) -> Transaction | None:
        row = self._db.query_one(
            f"SELECT {_COLUMNS} FROM transactions WHERE id = ?", (transaction_id,)
        )
        return _from_row(row) if row is not None else None

    def list_month(self, month: str) -> list[Transaction]:
        """Lançamentos do mês (AAAA-MM), do mais recente para o mais antigo."""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM transactions WHERE substr(date, 1, 7) = ?"
            " ORDER BY date DESC, id DESC",
            (month,),
        )
        return [_from_row(row) for row in rows]

    def search(self, words: Sequence[str], limit: int) -> list[Transaction]:
        """Os que têm todas as palavras na descrição ou na categoria, do mais recente."""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM transactions"
            f" WHERE {has_words("description || ' ' || category", words)}"
            " ORDER BY date DESC, id DESC LIMIT ?",
            (*words, limit),
        )
        return [_from_row(row) for row in rows]

    def between(self, start: str, end: str) -> list[Transaction]:
        """Os desses meses (AAAA-MM), do mais novo para o mais antigo."""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM transactions"
            " WHERE substr(date, 1, 7) BETWEEN ? AND ?"
            " ORDER BY date DESC, id DESC",
            (start, end),
        )
        return [_from_row(row) for row in rows]

    def near(self, kind: Kind, cents: int, day: date, margin: timedelta) -> list[Transaction]:
        """Os do mesmo valor perto desse dia, do mais perto para o mais longe."""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM transactions"
            " WHERE kind = ? AND amount_cents = ? AND date BETWEEN ? AND ?"
            " ORDER BY abs(julianday(date) - julianday(?)), id",
            (
                kind,
                cents,
                (day - margin).isoformat(),
                (day + margin).isoformat(),
                day.isoformat(),
            ),
        )
        return [_from_row(row) for row in rows]

    def total(self, month: str, kind: Kind) -> int:
        row = self._db.query_one(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM transactions"
            " WHERE substr(date, 1, 7) = ? AND kind = ?",
            (month, kind),
        )
        return int(row[0]) if row is not None else 0

    def spent_on(self, day: date) -> int:
        row = self._db.query_one(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE date = ? AND kind = ?",
            (day.isoformat(), Kind.expense),
        )
        return int(row[0]) if row is not None else 0

    def expenses_by_category(self, month: str) -> list[CategoryTotal]:
        rows = self._db.query(
            "SELECT category, SUM(amount_cents) AS total FROM transactions"
            " WHERE substr(date, 1, 7) = ? AND kind = 'expense'"
            " GROUP BY category ORDER BY total DESC, category",
            (month,),
        )
        return [CategoryTotal(category=r["category"], total_cents=r["total"]) for r in rows]

    def first_day(self) -> date | None:
        """O dia do lançamento mais antigo: quando a pessoa começou a anotar."""
        row = self._db.query_one("SELECT MIN(date) AS first FROM transactions")
        return date.fromisoformat(row["first"]) if row is not None and row["first"] else None

    def since(self, day: date) -> list[Transaction]:
        """Do mais antigo para o mais novo."""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM transactions WHERE date >= ? ORDER BY date, id",
            (day.isoformat(),),
        )
        return [_from_row(row) for row in rows]

    def last_categories(self, kind: Kind, limit: int = 1000) -> list[tuple[str, str]]:
        """(descrição, categoria), do lançamento mais novo para o mais antigo."""
        rows = self._db.query(
            "SELECT description, category FROM transactions WHERE kind = ?"
            " ORDER BY id DESC LIMIT ?",
            (kind, limit),
        )
        return [(row["description"], row["category"]) for row in rows]

    def categories(self) -> list[str]:
        rows = self._db.query(
            "SELECT category FROM transactions GROUP BY category ORDER BY COUNT(*) DESC, category"
        )
        return [str(row["category"]) for row in rows]

    def replace(self, item: Transaction) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE transactions"
                " SET kind = ?, amount_cents = ?, description = ?, category = ?, date = ?"
                " WHERE id = ?",
                (
                    item.kind,
                    item.amount_cents,
                    item.description,
                    item.category,
                    item.date.isoformat(),
                    item.id,
                ),
            )

    def remove(self, transaction_id: int) -> None:
        with self._db.transaction():
            self._db.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
