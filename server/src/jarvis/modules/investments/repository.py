"""Todo o SQL dos investimentos mora aqui."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime

from jarvis.core.database import Database
from jarvis.modules.investments.models import InvestmentKind, Move, MoveKind, Plan


@dataclass(frozen=True)
class InvestmentRow:
    id: int
    name: str
    kind: InvestmentKind
    rate: int | None
    taxed: bool
    note: str


class InvestmentRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def all(self) -> list[InvestmentRow]:
        rows = self._db.query("SELECT * FROM investments ORDER BY id")
        return [
            InvestmentRow(
                id=r["id"],
                name=r["name"],
                kind=InvestmentKind(r["kind"]),
                rate=r["rate"],
                taxed=bool(r["taxed"]),
                note=r["note"],
            )
            for r in rows
        ]

    def add(self, row: InvestmentRow, now: datetime) -> int:
        """O id de `row` é ignorado."""
        cursor = self._db.execute(
            "INSERT INTO investments (name, kind, rate, taxed, note, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                row.name,
                row.kind,
                row.rate,
                row.taxed,
                row.note,
                now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            ),
        )
        return int(cursor.lastrowid or 0)

    def replace(self, row: InvestmentRow) -> None:
        self._db.execute(
            "UPDATE investments SET name = ?, kind = ?, rate = ?, taxed = ?, note = ? WHERE id = ?",
            (row.name, row.kind, row.rate, row.taxed, row.note, row.id),
        )

    def remove(self, investment_id: int) -> None:
        self._db.execute("DELETE FROM investments WHERE id = ?", (investment_id,))

    # --- Movimentos ---

    def moves(self) -> dict[int, list[Move]]:
        rows = self._db.query("SELECT * FROM investment_moves ORDER BY date, id")
        found: dict[int, list[Move]] = defaultdict(list)
        for r in rows:
            found[r["investment_id"]].append(
                Move(
                    id=r["id"],
                    date=date.fromisoformat(r["date"]),
                    kind=MoveKind(r["kind"]),
                    amount_cents=r["amount_cents"],
                )
            )
        return found

    def add_move(self, investment_id: int, day: date, kind: MoveKind, cents: int) -> None:
        if kind is MoveKind.balance:  # um saldo por dia: o último que a pessoa disse
            self._db.execute(
                "DELETE FROM investment_moves WHERE investment_id = ? AND date = ? AND kind = ?",
                (investment_id, day.isoformat(), kind),
            )
        self._db.execute(
            "INSERT INTO investment_moves (investment_id, date, kind, amount_cents)"
            " VALUES (?, ?, ?, ?)",
            (investment_id, day.isoformat(), kind, cents),
        )

    def remove_move(self, move_id: int) -> bool:
        return (
            self._db.execute("DELETE FROM investment_moves WHERE id = ?", (move_id,)).rowcount > 0
        )

    # --- Aporte automático ---

    def plans(self) -> dict[int, list[Plan]]:
        found: dict[int, list[Plan]] = defaultdict(list)
        for r in self._db.query("SELECT * FROM investment_plans ORDER BY from_date"):
            found[r["investment_id"]].append(
                Plan(
                    from_date=date.fromisoformat(r["from_date"]),
                    own_cents=r["own_cents"],
                    company_cents=r["company_cents"],
                    day=r["day"],
                )
            )
        return found

    def set_plan(self, investment_id: int, plan: Plan) -> None:
        self._db.execute(
            "INSERT INTO investment_plans (investment_id, from_date, own_cents, company_cents, day)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT (investment_id, from_date) DO UPDATE SET"
            " own_cents = excluded.own_cents, company_cents = excluded.company_cents,"
            " day = excluded.day",
            (
                investment_id,
                plan.from_date.isoformat(),
                plan.own_cents,
                plan.company_cents,
                plan.day,
            ),
        )

    # --- CDI ---

    def rates(self) -> dict[date, int]:
        rows = self._db.query("SELECT date, rate FROM cdi_rates")
        return {date.fromisoformat(r["date"]): r["rate"] for r in rows}

    def put_rates(self, rates: dict[date, int]) -> None:
        for day, rate in rates.items():
            self._db.execute(
                "INSERT INTO cdi_rates (date, rate) VALUES (?, ?)"
                " ON CONFLICT (date) DO UPDATE SET rate = excluded.rate",
                (day.isoformat(), rate),
            )

    # --- Inflação ---

    def inflation(self) -> tuple[date, int] | None:
        """O mês mais novo publicado, pelo primeiro dia dele."""
        row = self._db.query_one("SELECT * FROM inflation_rates ORDER BY month DESC LIMIT 1")
        return (date.fromisoformat(f"{row['month']}-01"), row["rate"]) if row else None

    def put_inflation(self, month: date, rate: int) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO inflation_rates (month, rate) VALUES (?, ?)",
            (f"{month:%Y-%m}", rate),
        )
