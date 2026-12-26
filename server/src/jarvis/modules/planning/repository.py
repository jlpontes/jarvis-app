"""Todo o SQL do planejamento mora aqui."""

import sqlite3
from dataclasses import dataclass
from datetime import date

from jarvis.core.database import Database
from jarvis.modules.finance.models import Kind


@dataclass(frozen=True)
class BillRow:
    id: int
    name: str
    kind: Kind
    amount_cents: int
    category: str
    day: int
    first_month: str


def _bill(row: sqlite3.Row) -> BillRow:
    return BillRow(
        id=row["id"],
        name=row["name"],
        kind=Kind(row["kind"]),
        amount_cents=row["amount_cents"],
        category=row["category"],
        day=row["day"],
        first_month=row["first_month"],
    )


class PlanningRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # --- Orçamentos ---

    def budgets(self) -> dict[str, int]:
        rows = self._db.query("SELECT * FROM planning_budgets ORDER BY category")
        return {row["category"]: row["limit_cents"] for row in rows}

    def set_budget(self, category: str, limit_cents: int | None) -> None:
        if limit_cents is None:
            self._db.execute("DELETE FROM planning_budgets WHERE category = ?", (category,))
            return
        self._db.execute(
            "INSERT INTO planning_budgets (category, limit_cents) VALUES (?, ?)"
            " ON CONFLICT (category) DO UPDATE SET limit_cents = excluded.limit_cents",
            (category, limit_cents),
        )

    # --- Contas fixas ---

    def bills(self) -> list[BillRow]:
        rows = self._db.query("SELECT * FROM planning_bills WHERE archived = 0 ORDER BY day, id")
        return [_bill(row) for row in rows]

    def add_bill(self, bill: BillRow) -> int:
        """O id de `bill` é ignorado."""
        cursor = self._db.execute(
            "INSERT INTO planning_bills (name, kind, amount_cents, category, day, first_month)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (bill.name, bill.kind, bill.amount_cents, bill.category, bill.day, bill.first_month),
        )
        return int(cursor.lastrowid or 0)

    def replace_bill(self, bill: BillRow) -> None:
        self._db.execute(
            "UPDATE planning_bills SET name = ?, kind = ?, amount_cents = ?, category = ?, day = ?"
            " WHERE id = ?",
            (bill.name, bill.kind, bill.amount_cents, bill.category, bill.day, bill.id),
        )

    def archive_bill(self, bill_id: int) -> None:
        self._db.execute("UPDATE planning_bills SET archived = 1 WHERE id = ?", (bill_id,))

    def paid(self, month: str) -> dict[int, tuple[int, int]]:
        """Contas pagas nesse mês: id → (id do lançamento, centavos)."""
        rows = self._db.query(
            "SELECT p.bill_id, t.id, t.amount_cents FROM planning_payments p"
            " JOIN transactions t ON t.id = p.transaction_id WHERE p.month = ?",
            (month,),
        )
        return {row["bill_id"]: (row["id"], row["amount_cents"]) for row in rows}

    def linked(self) -> set[int]:
        """Lançamentos que já pagam alguma conta."""
        rows = self._db.query("SELECT transaction_id FROM planning_payments")
        return {row["transaction_id"] for row in rows}

    def pay(self, bill_id: int, month: str, transaction_id: int) -> None:
        self._db.execute(
            "INSERT INTO planning_payments (bill_id, month, transaction_id) VALUES (?, ?, ?)",
            (bill_id, month, transaction_id),
        )

    # --- Liberdade ---

    def reserve(self) -> tuple[date, int] | None:
        row = self._db.query_one("SELECT * FROM planning_reserves ORDER BY date DESC LIMIT 1")
        return (date.fromisoformat(row["date"]), row["amount_cents"]) if row is not None else None

    def set_reserve(self, day: date, amount_cents: int) -> None:
        self._db.execute(
            "INSERT INTO planning_reserves (date, amount_cents) VALUES (?, ?)"
            " ON CONFLICT (date) DO UPDATE SET amount_cents = excluded.amount_cents",
            (day.isoformat(), amount_cents),
        )

    def settings(self) -> tuple[int | None, int | None]:
        """(meta em meses, custo mensal informado)."""
        row = self._db.query_one("SELECT goal_months, cost_cents FROM planning_settings")
        return (row["goal_months"], row["cost_cents"]) if row is not None else (None, None)

    def save_settings(self, goal_months: int | None, cost_cents: int | None) -> None:
        self._db.execute(
            "UPDATE planning_settings SET goal_months = ?, cost_cents = ? WHERE id = 1",
            (goal_months, cost_cents),
        )
