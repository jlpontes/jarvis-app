"""Todo o SQL das faturas mora aqui."""

import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

from jarvis.core.database import Database
from jarvis.core.text import plain
from jarvis.modules.cards.models import CardItem, ItemKind, StoredItem, StoredStatement
from jarvis.modules.finance.models import DEFAULT_CATEGORY, Kind

_NOT_CARD = re.compile(r"\b(pix|dinheiro|debito|boleto|transferencia)\b")

# A categoria corrigida em Dinheiro vale mais que a da importação.
_ITEMS = (
    "SELECT i.*, COALESCE(t.category, i.category) AS shown_category"
    " FROM card_items i LEFT JOIN transactions t ON t.id = i.transaction_id"
)


def _item(row: sqlite3.Row) -> StoredItem:
    return StoredItem(
        id=row["id"],
        statement_id=row["statement_id"],
        date=date.fromisoformat(row["date"]),
        title=row["title"],
        merchant=row["merchant"],
        name=row["name"],
        amount_cents=row["amount_cents"],
        kind=ItemKind(row["kind"]),
        category=row["shown_category"],
        installment=row["installment"],
        installments=row["installments"],
        transaction_id=row["transaction_id"],
        owned=bool(row["owned"]),
    )


def _statement(row: sqlite3.Row) -> StoredStatement:
    return StoredStatement(
        id=row["id"],
        card=row["card"],
        due_date=date.fromisoformat(row["due_date"]),
        imported_at=datetime.fromisoformat(row["imported_at"]),
        total_cents=row["total_cents"],
        checked=bool(row["checked"]),
    )


class CardsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def statements(self) -> list[StoredStatement]:
        """Da mais nova para a mais antiga."""
        rows = self._db.query("SELECT * FROM card_statements ORDER BY due_date DESC, id DESC")
        return [_statement(row) for row in rows]

    def put_statement(self, card: str, due_date: date, now: datetime) -> int:
        stamp = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        row = self._db.query_one(
            "INSERT INTO card_statements (card, due_date, imported_at) VALUES (?, ?, ?)"
            " ON CONFLICT (card, due_date) DO UPDATE SET imported_at = excluded.imported_at"
            " RETURNING id",
            (card, due_date.isoformat(), stamp),
        )
        assert row is not None
        return int(row["id"])

    def set_total(self, statement_id: int, cents: int | None, *, checked: bool) -> None:
        self._db.execute(
            "UPDATE card_statements SET total_cents = ?, checked = ? WHERE id = ?",
            (cents, checked, statement_id),
        )

    def remove_statement(self, statement_id: int) -> None:
        self._db.execute("DELETE FROM card_statements WHERE id = ?", (statement_id,))

    def items(self, statement_id: int) -> list[StoredItem]:
        rows = self._db.query(
            f"{_ITEMS} WHERE i.statement_id = ? ORDER BY i.date DESC, i.id", (statement_id,)
        )
        return [_item(row) for row in rows]

    def of_merchant(self, merchant: str) -> list[StoredItem]:
        rows = self._db.query(f"{_ITEMS} WHERE i.merchant = ? ORDER BY i.id", (merchant,))
        return [_item(row) for row in rows]

    def learned(self) -> dict[str, tuple[ItemKind, str | None]]:
        """Como cada lugar foi classificado da última vez. Sem categoria: era só um palpite."""
        rows = self._db.query(
            "SELECT i.merchant, i.kind, COALESCE(t.category, i.category) AS category,"
            " i.chosen OR COALESCE(t.category, i.category) <> i.category AS chosen"
            " FROM card_items i LEFT JOIN transactions t ON t.id = i.transaction_id"
            " WHERE i.kind IN ('purchase', 'loan', 'aside') ORDER BY i.id"
        )
        found: dict[str, tuple[ItemKind, str | None]] = {}
        for row in rows:
            merchant, category = row["merchant"], row["category"]
            before = found.get(merchant)
            # As compras seguintes de um "outros" escolhido herdam a escolha.
            kept = row["chosen"] or (before is not None and before[1] == category)
            known = category if kept or category != DEFAULT_CATEGORY else None
            found[merchant] = ItemKind(row["kind"]), known
        return found

    def add_item(
        self, statement_id: int, item: CardItem, transaction_id: int | None, owned: bool
    ) -> None:
        self._db.execute(
            "INSERT INTO card_items (statement_id, date, title, merchant, name, amount_cents,"
            " kind, category, installment, installments, transaction_id, owned)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                statement_id,
                item.date.isoformat(),
                item.title,
                item.merchant,
                item.name,
                item.amount_cents,
                item.kind,
                item.category,
                item.installment,
                item.installments,
                transaction_id,
                owned,
            ),
        )

    def classify(self, item: StoredItem) -> None:
        self._db.execute(
            "UPDATE card_items SET kind = ?, category = ?, transaction_id = ?, owned = ?,"
            " chosen = 1 WHERE id = ?",
            (item.kind, item.category, item.transaction_id, item.owned, item.id),
        )

    def remove_item(self, item_id: int) -> None:
        self._db.execute("DELETE FROM card_items WHERE id = ?", (item_id,))

    def attached(self) -> set[int]:
        """Lançamentos que vieram de alguma fatura, ou que ela reconheceu."""
        rows = self._db.query(
            "SELECT transaction_id FROM card_items WHERE transaction_id IS NOT NULL"
        )
        return {row["transaction_id"] for row in rows}

    def matching(self, item: CardItem, taken: set[int]) -> tuple[int, str] | None:
        """Um lançamento que a pessoa já tinha feito: mesmo valor, até 2 dias de distância. O que
        ela disse que pagou de outro jeito ("Pão, pix") não veio do cartão."""
        kind = Kind.expense if item.amount_cents > 0 else Kind.income
        margin = timedelta(days=2)
        rows = self._db.query(
            "SELECT t.id, t.description FROM transactions t"
            " WHERE t.kind = ? AND t.amount_cents = ? AND t.date BETWEEN ? AND ?"
            " AND NOT EXISTS (SELECT 1 FROM card_items i WHERE i.transaction_id = t.id)"
            " ORDER BY abs(julianday(t.date) - julianday(?)), t.id",
            (
                kind,
                abs(item.amount_cents),
                (item.date - margin).isoformat(),
                (item.date + margin).isoformat(),
                item.date.isoformat(),
            ),
        )
        return next(
            (
                (r["id"], r["description"])
                for r in rows
                if r["id"] not in taken and not _NOT_CARD.search(plain(r["description"]))
            ),
            None,
        )
