"""Todo o SQL do salário mora aqui."""

import sqlite3
from dataclasses import dataclass

from jarvis.core.database import Database
from jarvis.modules.payroll.models import Terms


@dataclass(frozen=True)
class MonthRow:
    month: str
    expected_minutes: int | None = None
    worked_minutes: int | None = None
    special_minutes: int = 0
    actual_cents: int | None = None


def _month(row: sqlite3.Row) -> MonthRow:
    return MonthRow(
        month=row["month"],
        expected_minutes=row["expected_minutes"],
        worked_minutes=row["worked_minutes"],
        special_minutes=row["special_minutes"],
        actual_cents=row["actual_cents"],
    )


class PayrollRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def terms(self) -> list[Terms]:
        """Do mais antigo para o mais novo."""
        rows = self._db.query("SELECT * FROM payroll_terms ORDER BY from_month")
        return [Terms.model_validate(dict(row)) for row in rows]

    def terms_for(self, month: str) -> Terms | None:
        """O combinado que valia no mês. O primeiro vale também para trás."""
        known = self.terms()
        return next((t for t in reversed(known) if t.from_month <= month), None) or next(
            iter(known), None
        )

    def save_terms(self, terms: Terms) -> None:
        fields = terms.model_dump()
        self._db.execute(
            f"INSERT OR REPLACE INTO payroll_terms ({', '.join(fields)})"
            f" VALUES ({', '.join('?' * len(fields))})",
            tuple(fields.values()),
        )

    def month(self, month: str) -> MonthRow:
        row = self._db.query_one("SELECT * FROM payroll_months WHERE month = ?", (month,))
        return _month(row) if row is not None else MonthRow(month)

    def paid(self) -> list[MonthRow]:
        rows = self._db.query(
            "SELECT * FROM payroll_months WHERE actual_cents IS NOT NULL ORDER BY month DESC"
        )
        return [_month(row) for row in rows]

    def save_month(self, row: MonthRow) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO payroll_months"
            " (month, expected_minutes, worked_minutes, special_minutes, actual_cents)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                row.month,
                row.expected_minutes,
                row.worked_minutes,
                row.special_minutes,
                row.actual_cents,
            ),
        )

    def income_bill(self) -> int | None:
        row = self._db.query_one("SELECT bill_id FROM payroll_income")
        return row["bill_id"] if row else None

    def link_income(self, bill_id: int) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO payroll_income (id, bill_id) VALUES (1, ?)", (bill_id,)
        )
