"""Todo o SQL do módulo de rotina mora aqui."""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from jarvis.core.database import Database
from jarvis.core.text import plain
from jarvis.modules.routine.models import (
    Habit,
    ItemIn,
    Mode,
    ModeItem,
    ModeLink,
    Rule,
    Unit,
)
from jarvis.modules.tasks.repository import to_db_timestamp


@dataclass(frozen=True)
class Checkin:
    habit_id: int
    date: date
    amount: int
    target: int | None
    min_target: int | None


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _habit(row: sqlite3.Row) -> Habit:
    return Habit(
        id=row["id"],
        name=row["name"],
        unit=Unit(row["unit"]),
        note=row["note"],
        weekly_target=row["weekly_target"],
        north=bool(row["north"]),
        remind_at=row["remind_at"],
    )


class RoutineRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    @property
    def db(self) -> Database:
        return self._db

    # --- Norte ---

    def north(self) -> str | None:
        row = self._db.query_one("SELECT north FROM routine_settings WHERE id = 1")
        return row["north"] if row is not None else None

    def set_north(self, text: str | None) -> None:
        self._db.execute("UPDATE routine_settings SET north = ? WHERE id = 1", (text,))

    def north_minutes(self, start: date, end: date) -> int:
        """Inclui hábitos arquivados: o que foi investido não some."""
        row = self._db.query_one(
            "SELECT COALESCE(SUM(c.amount), 0) FROM routine_checkins c"
            " JOIN routine_habits h ON h.id = c.habit_id"
            " WHERE h.north = 1 AND h.unit = 'minutes' AND c.date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        )
        return int(row[0]) if row is not None else 0

    # --- Hábitos ---

    def habits(self) -> list[Habit]:
        rows = self._db.query("SELECT * FROM routine_habits WHERE archived = 0 ORDER BY id")
        return [_habit(row) for row in rows]

    def archived_habit(self, name: str, unit: Unit) -> int | None:
        rows = self._db.query(
            "SELECT id, name FROM routine_habits WHERE archived = 1 AND unit = ? ORDER BY id DESC",
            (unit.value,),
        )
        return next((row["id"] for row in rows if plain(row["name"]) == plain(name)), None)

    def any_habit(self, habit_id: int) -> Habit | None:
        """Também um arquivado: o que já foi feito continua valendo."""
        row = self._db.query_one("SELECT * FROM routine_habits WHERE id = ?", (habit_id,))
        return _habit(row) if row is not None else None

    def total_between(self, habit_id: int, start: date, end: date) -> tuple[int, int]:
        """(quantos dias, quanto ao todo)."""
        row = self._db.query_one(
            "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM routine_checkins"
            " WHERE habit_id = ? AND date BETWEEN ? AND ?",
            (habit_id, start.isoformat(), end.isoformat()),
        )
        return (int(row[0]), int(row[1])) if row is not None else (0, 0)

    def has_checkins(self, habit_id: int) -> bool:
        sql = "SELECT 1 FROM routine_checkins WHERE habit_id = ? LIMIT 1"
        return self._db.query_one(sql, (habit_id,)) is not None

    def save_habit(self, habit_id: int | None, habit: Habit) -> int:
        values = (habit.name, habit.unit.value, habit.note, habit.weekly_target, int(habit.north))
        if habit_id is None:
            cursor = self._db.execute(
                "INSERT INTO routine_habits (name, unit, note, weekly_target, north)"
                " VALUES (?, ?, ?, ?, ?)",
                values,
            )
            return int(cursor.lastrowid or 0)
        self._db.execute(
            "UPDATE routine_habits SET name = ?, unit = ?, note = ?, weekly_target = ?,"
            " north = ?, archived = 0 WHERE id = ?",
            (*values, habit_id),
        )
        return habit_id

    def remind(self, habit_id: int, at: str | None, now: datetime) -> None:
        """A mesma hora de antes não conta como uma escolha nova."""
        self._db.execute(
            "UPDATE routine_habits SET remind_at = ?, remind_since = ?"
            " WHERE id = ? AND remind_at IS NOT ?",
            (at, to_db_timestamp(now) if at else None, habit_id, at),
        )

    def reminders(self) -> list[tuple[int, str, datetime]]:
        """(hábito, hora, quando foi escolhida)."""
        rows = self._db.query(
            "SELECT id, remind_at, remind_since FROM routine_habits"
            " WHERE archived = 0 AND remind_at IS NOT NULL ORDER BY remind_at, id"
        )
        return [(r["id"], r["remind_at"], datetime.fromisoformat(r["remind_since"])) for r in rows]

    def archive_habit(self, habit_id: int) -> None:
        self._db.execute("DELETE FROM routine_items WHERE habit_id = ?", (habit_id,))
        self._db.execute("UPDATE routine_habits SET archived = 1 WHERE id = ?", (habit_id,))

    # --- Modos ---

    def modes(self) -> list[Mode]:
        items: dict[int, list[ModeItem]] = {}
        rows = self._db.query(
            "SELECT i.*, COALESCE(i.title, h.name) AS shown FROM routine_items i"
            " LEFT JOIN routine_habits h ON h.id = i.habit_id"
            " ORDER BY i.start_time IS NULL, i.start_time, i.id"
        )
        for row in rows:
            items.setdefault(row["mode_id"], []).append(
                ModeItem(
                    habit_id=row["habit_id"],
                    title=row["shown"],
                    note=row["note"],
                    start_time=row["start_time"],
                    end_time=row["end_time"],
                    target=row["target"],
                    min_target=row["min_target"],
                )
            )
        return [
            Mode(
                id=row["id"],
                name=row["name"],
                is_default=bool(row["is_default"]),
                items=items.get(row["id"], []),
            )
            for row in self._db.query("SELECT * FROM routine_modes ORDER BY id")
        ]

    def save_mode(self, mode_id: int | None, name: str, items: Sequence[ItemIn]) -> None:
        if mode_id is None:
            row = self._db.query_one(
                "INSERT INTO routine_modes (name) VALUES (?) RETURNING id", (name,)
            )
            assert row is not None
            mode_id = int(row["id"])
        else:
            self._db.execute("UPDATE routine_modes SET name = ? WHERE id = ?", (name, mode_id))
            self._db.execute("DELETE FROM routine_items WHERE mode_id = ?", (mode_id,))
        for item in items:
            self._db.execute(
                "INSERT INTO routine_items (mode_id, habit_id, title, note, start_time, end_time,"
                " target, min_target) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    mode_id,
                    item.habit_id,
                    item.title,
                    item.note,
                    item.start_time,
                    item.end_time,
                    item.target,
                    item.min_target,
                ),
            )

    def remove_mode(self, mode_id: int) -> None:
        self._db.execute("DELETE FROM routine_modes WHERE id = ?", (mode_id,))

    # --- Quando cada modo vale ---

    def rules(self) -> list[Rule]:
        return [
            Rule(
                id=row["id"],
                mode_id=row["mode_id"],
                label=row["label"],
                weekdays=[int(day) for day in row["weekdays"].split(",")],
                start_date=_day(row["start_date"]),
                end_date=_day(row["end_date"]),
            )
            for row in self._db.query("SELECT * FROM routine_rules ORDER BY id")
        ]

    def save_rule(self, rule_id: int | None, rule: Rule) -> None:
        values = (
            rule.mode_id,
            rule.label,
            ",".join(map(str, rule.weekdays)),
            rule.start_date.isoformat() if rule.start_date else None,
            rule.end_date.isoformat() if rule.end_date else None,
        )
        if rule_id is None:
            self._db.execute(
                "INSERT INTO routine_rules (mode_id, label, weekdays, start_date, end_date)"
                " VALUES (?, ?, ?, ?, ?)",
                values,
            )
        else:
            self._db.execute(
                "UPDATE routine_rules SET mode_id = ?, label = ?, weekdays = ?, start_date = ?,"
                " end_date = ? WHERE id = ?",
                (*values, rule_id),
            )

    def remove_rule(self, rule_id: int) -> bool:
        cursor = self._db.execute("DELETE FROM routine_rules WHERE id = ?", (rule_id,))
        return cursor.rowcount > 0

    def links(self) -> list[ModeLink]:
        rows = self._db.query("SELECT name, mode_id FROM routine_links ORDER BY name")
        return [ModeLink(name=row["name"], mode_id=row["mode_id"]) for row in rows]

    def set_link(self, name: str, mode_id: int | None) -> None:
        self._db.execute("DELETE FROM routine_links WHERE title = ?", (plain(name),))
        if mode_id is not None:
            self._db.execute(
                "INSERT INTO routine_links (title, name, mode_id) VALUES (?, ?, ?)",
                (plain(name), name, mode_id),
            )

    def holiday_mode(self) -> int | None:
        row = self._db.query_one("SELECT holiday_mode_id FROM routine_settings WHERE id = 1")
        return row["holiday_mode_id"] if row is not None else None

    def set_holiday_mode(self, mode_id: int | None) -> None:
        self._db.execute("UPDATE routine_settings SET holiday_mode_id = ? WHERE id = 1", (mode_id,))

    def chosen(self, start: date, end: date) -> dict[date, int]:
        rows = self._db.query(
            "SELECT date, mode_id FROM routine_days WHERE date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        )
        return {date.fromisoformat(row["date"]): row["mode_id"] for row in rows}

    def choose(self, day: date, mode_id: int) -> None:
        self._db.execute(
            "INSERT INTO routine_days (date, mode_id) VALUES (?, ?)"
            " ON CONFLICT (date) DO UPDATE SET mode_id = excluded.mode_id",
            (day.isoformat(), mode_id),
        )

    def unchoose(self, start: date, end: date) -> None:
        self._db.execute(
            "DELETE FROM routine_days WHERE date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        )

    # --- Registros ---

    def checkins(self, start: date, end: date) -> list[Checkin]:
        rows = self._db.query(
            "SELECT habit_id, date, amount, target, min_target FROM routine_checkins"
            " WHERE date BETWEEN ? AND ? ORDER BY date, habit_id",
            (start.isoformat(), end.isoformat()),
        )
        return [
            Checkin(
                habit_id=row["habit_id"],
                date=date.fromisoformat(row["date"]),
                amount=row["amount"],
                target=row["target"],
                min_target=row["min_target"],
            )
            for row in rows
        ]

    def first_checkins(self) -> dict[int, date]:
        """O dia do primeiro registro de cada hábito."""
        rows = self._db.query(
            "SELECT habit_id, MIN(date) AS first FROM routine_checkins GROUP BY habit_id"
        )
        return {row["habit_id"]: date.fromisoformat(row["first"]) for row in rows}

    def put_checkin(self, checkin: Checkin, now: datetime) -> None:
        """Quantidade 0 apaga o registro."""
        key = (checkin.habit_id, checkin.date.isoformat())
        if checkin.amount == 0:
            self._db.execute("DELETE FROM routine_checkins WHERE habit_id = ? AND date = ?", key)
            return
        self._db.execute(
            "INSERT INTO routine_checkins"
            " (habit_id, date, amount, target, min_target, updated_at) VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (habit_id, date) DO UPDATE SET amount = excluded.amount,"
            " target = excluded.target, min_target = excluded.min_target,"
            " updated_at = excluded.updated_at",
            (*key, checkin.amount, checkin.target, checkin.min_target, to_db_timestamp(now)),
        )
