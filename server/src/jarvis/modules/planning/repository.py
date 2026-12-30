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
    on_card: bool = False


def _bill(row: sqlite3.Row) -> BillRow:
    return BillRow(
        id=row["id"],
        name=row["name"],
        kind=Kind(row["kind"]),
        amount_cents=row["amount_cents"],
        category=row["category"],
        day=row["day"],
        first_month=row["first_month"],
        on_card=bool(row["on_card"]),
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

    def ended(self) -> list[str]:
        rows = self._db.query("SELECT name FROM planning_bills WHERE archived = 1")
        return [row["name"] for row in rows]

    def add_bill(self, bill: BillRow) -> int:
        """O id de `bill` é ignorado."""
        cursor = self._db.execute(
            "INSERT INTO planning_bills"
            " (name, kind, amount_cents, category, day, first_month, on_card)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                bill.name,
                bill.kind,
                bill.amount_cents,
                bill.category,
                bill.day,
                bill.first_month,
                bill.on_card,
            ),
        )
        return int(cursor.lastrowid or 0)

    def replace_bill(self, bill: BillRow) -> None:
        self._db.execute(
            "UPDATE planning_bills SET name = ?, kind = ?, amount_cents = ?, category = ?, day = ?,"
            " on_card = ? WHERE id = ?",
            (
                bill.name,
                bill.kind,
                bill.amount_cents,
                bill.category,
                bill.day,
                bill.on_card,
                bill.id,
            ),
        )

    def archive_bill(self, bill_id: int) -> None:
        self._db.execute("UPDATE planning_bills SET archived = 1 WHERE id = ?", (bill_id,))

    def has_payments(self, bill_id: int) -> bool:
        sql = "SELECT 1 FROM planning_payments WHERE bill_id = ? LIMIT 1"
        return self._db.query_one(sql, (bill_id,)) is not None

    def remove_bill(self, bill_id: int) -> None:
        self._db.execute("DELETE FROM planning_bills WHERE id = ?", (bill_id,))

    def paid(self, month: str) -> dict[int, tuple[int, int]]:
        """Contas pagas nesse mês: id → (id do lançamento, centavos)."""
        rows = self._db.query(
            "SELECT p.bill_id, t.id, t.amount_cents FROM planning_payments p"
            " JOIN transactions t ON t.id = p.transaction_id WHERE p.month = ?",
            (month,),
        )
        return {row["bill_id"]: (row["id"], row["amount_cents"]) for row in rows}

    def linked(self, *, active: bool = False) -> set[int]:
        """Lançamentos que já pagam alguma conta. `active`: sem as encerradas, para uma conta
        cadastrada de novo reconhecer o que já foi pago."""
        rows = self._db.query(
            "SELECT p.transaction_id FROM planning_payments p"
            " JOIN planning_bills b ON b.id = p.bill_id WHERE NOT ? OR b.archived = 0",
            (active,),
        )
        return {row["transaction_id"] for row in rows}

    def pay(self, bill_id: int, month: str, transaction_id: int, *, owned: bool) -> None:
        self._db.execute(
            "INSERT INTO planning_payments (bill_id, month, transaction_id, owned)"
            " VALUES (?, ?, ?, ?)",
            (bill_id, month, transaction_id, owned),
        )

    def disown(self, transaction_id: int) -> None:
        """A fatura também trouxe este lançamento: reabrir a conta não pode mais apagá-lo."""
        self._db.execute(
            "UPDATE planning_payments SET owned = 0 WHERE transaction_id = ?", (transaction_id,)
        )

    def payment(self, bill_id: int, month: str) -> tuple[int, bool] | None:
        """(id do lançamento, se ele foi criado pelo pagamento)."""
        row = self._db.query_one(
            "SELECT transaction_id, owned FROM planning_payments WHERE bill_id = ? AND month = ?",
            (bill_id, month),
        )
        return (row["transaction_id"], bool(row["owned"])) if row is not None else None

    def unpay(self, bill_id: int, month: str) -> None:
        self._db.execute(
            "DELETE FROM planning_payments WHERE bill_id = ? AND month = ?", (bill_id, month)
        )

    # --- Que lançamento é de que conta ---

    def aliases(self) -> dict[str, int]:
        rows = self._db.query("SELECT place, bill_id FROM planning_aliases")
        return {row["place"]: row["bill_id"] for row in rows}

    def set_alias(self, place: str, bill_id: int) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO planning_aliases (place, bill_id) VALUES (?, ?)",
            (place, bill_id),
        )

    def forget_alias(self, place: str, bill_id: int) -> None:
        self._db.execute(
            "DELETE FROM planning_aliases WHERE place = ? AND bill_id = ?", (place, bill_id)
        )

    def refusals(self) -> set[tuple[int, int]]:
        rows = self._db.query("SELECT bill_id, transaction_id FROM planning_refusals")
        return {(row["bill_id"], row["transaction_id"]) for row in rows}

    def refuse(self, bill_id: int, transaction_id: int, refused: bool = True) -> None:
        sql = (
            "INSERT OR IGNORE INTO planning_refusals (bill_id, transaction_id) VALUES (?, ?)"
            if refused
            else "DELETE FROM planning_refusals WHERE bill_id = ? AND transaction_id = ?"
        )
        self._db.execute(sql, (bill_id, transaction_id))

    # --- Liberdade ---

    def reserve(self) -> tuple[date, int] | None:
        row = self._db.query_one("SELECT * FROM planning_reserves ORDER BY date DESC LIMIT 1")
        return (date.fromisoformat(row["date"]), row["amount_cents"]) if row is not None else None

    def reserves(self) -> list[tuple[date, int]]:
        """Cada total informado, do mais antigo para o mais novo."""
        rows = self._db.query("SELECT * FROM planning_reserves ORDER BY date")
        return [(date.fromisoformat(r["date"]), r["amount_cents"]) for r in rows]

    def set_reserve(self, day: date, amount_cents: int) -> None:
        self._db.execute(
            "INSERT INTO planning_reserves (date, amount_cents) VALUES (?, ?)"
            " ON CONFLICT (date) DO UPDATE SET amount_cents = excluded.amount_cents",
            (day.isoformat(), amount_cents),
        )

    def remove_reserve(self, day: date) -> bool:
        cursor = self._db.execute(
            "DELETE FROM planning_reserves WHERE date = ?", (day.isoformat(),)
        )
        return cursor.rowcount > 0

    def settings(self) -> tuple[int | None, int | None]:
        """(meta em meses, custo mensal informado)."""
        row = self._db.query_one("SELECT goal_months, cost_cents FROM planning_settings")
        return (row["goal_months"], row["cost_cents"]) if row is not None else (None, None)

    def save_settings(self, goal_months: int | None, cost_cents: int | None) -> None:
        self._db.execute(
            "UPDATE planning_settings SET goal_months = ?, cost_cents = ? WHERE id = 1",
            (goal_months, cost_cents),
        )
