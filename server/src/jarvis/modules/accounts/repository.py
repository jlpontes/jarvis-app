"""Todo o SQL do extrato mora aqui."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime

from jarvis.core.database import Database
from jarvis.modules.accounts.models import AccountImport, LineKind


@dataclass(frozen=True)
class NewLine:
    key: str
    bank_id: str | None
    date: date
    title: str
    description: str
    place: str
    cents: int
    kind: LineKind
    chosen: bool  # a pessoa trocou a sugestão: vale para as próximas
    transaction_id: int | None
    owned: bool


@dataclass(frozen=True)
class OldLine:
    account: str
    key: str
    bank_id: str | None
    date: date
    description: str
    cents: int


def _import(row: sqlite3.Row) -> AccountImport:
    return AccountImport(
        id=row["id"],
        account=row["account"],
        first_day=date.fromisoformat(row["first_day"]),
        last_day=date.fromisoformat(row["last_day"]),
        imported_at=datetime.fromisoformat(row["imported_at"]),
        income_cents=row["income"],
        expense_cents=row["expense"],
        count=row["count"],
    )


class AccountsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def imports(self) -> list[AccountImport]:
        """Do período mais novo para o mais antigo."""
        rows = self._db.query(
            "SELECT i.*, COUNT(CASE WHEN l.kind = 'counts' THEN 1 END) AS count,"
            " COALESCE(SUM(CASE WHEN l.kind = 'counts' THEN MAX(l.amount_cents, 0) END), 0)"
            "   AS income,"
            " COALESCE(SUM(CASE WHEN l.kind = 'counts' THEN MAX(-l.amount_cents, 0) END), 0)"
            "   AS expense"
            " FROM account_imports i LEFT JOIN account_lines l ON l.import_id = i.id"
            " GROUP BY i.id ORDER BY i.last_day DESC, i.id DESC"
        )
        return [_import(row) for row in rows]

    def add_import(self, account: str, first: date, last: date, now: datetime) -> int:
        stamp = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        cursor = self._db.execute(
            "INSERT INTO account_imports (account, first_day, last_day, imported_at)"
            " VALUES (?, ?, ?, ?)",
            (account, first.isoformat(), last.isoformat(), stamp),
        )
        return int(cursor.lastrowid or 0)

    def remove_import(self, import_id: int) -> None:
        self._db.execute("DELETE FROM account_imports WHERE id = ?", (import_id,))

    def add_line(self, import_id: int, account: str, line: NewLine) -> None:
        self._db.execute(
            "INSERT INTO account_lines (import_id, account, line_key, bank_id, date, title,"
            " description, place, amount_cents, kind, chosen, transaction_id, owned)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                import_id,
                account,
                line.key,
                line.bank_id,
                line.date.isoformat(),
                line.title,
                line.description,
                line.place,
                line.cents,
                line.kind,
                line.chosen,
                line.transaction_id,
                line.owned,
            ),
        )

    def seen(self, account: str) -> tuple[set[str], set[tuple[str, int]]]:
        """(chaves, identificador do banco com o valor) das linhas que já vieram desta conta."""
        rows = self._db.query(
            "SELECT line_key, bank_id, amount_cents FROM account_lines WHERE account = ?",
            (account,),
        )
        return (
            {r["line_key"] for r in rows},
            {(r["bank_id"], r["amount_cents"]) for r in rows if r["bank_id"]},
        )

    def between(self, first: date, last: date) -> list[OldLine]:
        """Tudo o que já veio nesses dias, de qualquer conta."""
        rows = self._db.query(
            "SELECT account, line_key, bank_id, date, description, amount_cents"
            " FROM account_lines WHERE date BETWEEN ? AND ? ORDER BY id",
            (first.isoformat(), last.isoformat()),
        )
        return [
            OldLine(
                r["account"],
                r["line_key"],
                r["bank_id"],
                date.fromisoformat(r["date"]),
                r["description"],
                r["amount_cents"],
            )
            for r in rows
        ]

    def learned(self) -> dict[tuple[str, bool], LineKind]:
        """O que a pessoa escolheu da última vez, por lugar e por sentido do dinheiro."""
        rows = self._db.query(
            "SELECT place, amount_cents > 0 AS came, kind FROM account_lines"
            " WHERE chosen = 1 ORDER BY id"
        )
        return {(r["place"], bool(r["came"])): LineKind(r["kind"]) for r in rows}

    def owned(self, import_id: int) -> list[int]:
        """Os lançamentos que nasceram desse extrato."""
        rows = self._db.query(
            "SELECT transaction_id FROM account_lines"
            " WHERE import_id = ? AND owned = 1 AND transaction_id IS NOT NULL",
            (import_id,),
        )
        return [r["transaction_id"] for r in rows]

    def attached(self) -> set[int]:
        """Lançamentos que vieram de algum extrato, ou que ele reconheceu."""
        rows = self._db.query(
            "SELECT transaction_id FROM account_lines WHERE transaction_id IS NOT NULL"
        )
        return {r["transaction_id"] for r in rows}
