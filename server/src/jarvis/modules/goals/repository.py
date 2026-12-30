"""Todo o SQL das metas mora aqui."""

import sqlite3
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from jarvis.core.database import Database, has_words
from jarvis.modules.goals.models import Follows, Measure
from jarvis.modules.tasks.repository import to_db_timestamp


@dataclass(frozen=True)
class GoalRow:
    id: int
    title: str
    why: str
    measure: Measure
    target: int | None
    unit: str | None
    follows: Follows
    investment_id: int | None
    habit_id: int | None
    due: date | None
    started: date
    done_on: date | None


@dataclass(frozen=True)
class EntryRow:
    id: int
    goal_id: int
    date: date
    total: int | None
    added: int | None


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _goal(row: sqlite3.Row) -> GoalRow:
    return GoalRow(
        id=row["id"],
        title=row["title"],
        why=row["why"],
        measure=Measure(row["measure"]),
        target=row["target"],
        unit=row["unit"],
        follows=Follows(row["follows"]),
        investment_id=row["investment_id"],
        habit_id=row["habit_id"],
        due=_day(row["due"]),
        started=date.fromisoformat(row["started"]),
        done_on=_day(row["done_on"]),
    )


def _entry(row: sqlite3.Row) -> EntryRow:
    return EntryRow(
        id=row["id"],
        goal_id=row["goal_id"],
        date=date.fromisoformat(row["date"]),
        total=row["total"],
        added=row["added"],
    )


class GoalRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def all(self) -> list[GoalRow]:
        """As abertas antes, pelo prazo; depois as concluídas, da mais nova."""
        rows = self._db.query(
            "SELECT * FROM goals ORDER BY done_on IS NOT NULL, done_on DESC, due IS NULL, due, id"
        )
        return [_goal(row) for row in rows]

    def find(self, goal_id: int) -> GoalRow | None:
        row = self._db.query_one("SELECT * FROM goals WHERE id = ?", (goal_id,))
        return _goal(row) if row is not None else None

    def search(self, words: Sequence[str], limit: int) -> list[GoalRow]:
        rows = self._db.query(
            f"SELECT * FROM goals WHERE {has_words('title', words)}"
            " ORDER BY done_on IS NOT NULL, id DESC LIMIT ?",
            (*words, limit),
        )
        return [_goal(row) for row in rows]

    def save(self, goal: GoalRow, now: datetime) -> int:
        """Com id 0, cria."""
        fields = (
            goal.title,
            goal.why,
            goal.measure,
            goal.target,
            goal.unit,
            goal.follows,
            goal.investment_id,
            goal.habit_id,
            goal.due.isoformat() if goal.due else None,
            goal.started.isoformat(),
            goal.done_on.isoformat() if goal.done_on else None,
        )
        if goal.id:
            self._db.execute(
                "UPDATE goals SET title = ?, why = ?, measure = ?, target = ?, unit = ?,"
                " follows = ?, investment_id = ?, habit_id = ?, due = ?, started = ?, done_on = ?"
                " WHERE id = ?",
                (*fields, goal.id),
            )
            return goal.id
        cursor = self._db.execute(
            "INSERT INTO goals (title, why, measure, target, unit, follows, investment_id,"
            " habit_id, due, started, done_on, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*fields, to_db_timestamp(now)),
        )
        return int(cursor.lastrowid or 0)

    def remove(self, goal_id: int) -> None:
        self._db.execute("DELETE FROM goals WHERE id = ?", (goal_id,))

    # --- O que a pessoa anotou ---

    def entries(self) -> dict[int, list[EntryRow]]:
        """Por meta, da mais antiga para a mais nova."""
        found: dict[int, list[EntryRow]] = defaultdict(list)
        for row in self._db.query("SELECT * FROM goal_entries ORDER BY date, id"):
            found[row["goal_id"]].append(_entry(row))
        return found

    def entry(self, entry_id: int) -> EntryRow | None:
        row = self._db.query_one("SELECT * FROM goal_entries WHERE id = ?", (entry_id,))
        return _entry(row) if row is not None else None

    def add_entry(self, goal_id: int, day: date, total: int | None, added: int | None) -> int:
        cursor = self._db.execute(
            "INSERT INTO goal_entries (goal_id, date, total, added) VALUES (?, ?, ?, ?)",
            (goal_id, day.isoformat(), total, added),
        )
        return int(cursor.lastrowid or 0)

    def remove_entry(self, entry_id: int) -> None:
        self._db.execute("DELETE FROM goal_entries WHERE id = ?", (entry_id,))

    # --- Passos ---

    def steps(self) -> dict[int, list[int]]:
        """Por meta, os números das tarefas."""
        found: dict[int, list[int]] = defaultdict(list)
        for row in self._db.query("SELECT goal_id, task_id FROM goal_steps ORDER BY task_id"):
            found[row["goal_id"]].append(row["task_id"])
        return found

    def add_step(self, goal_id: int, task_id: int) -> None:
        self._db.execute(
            "INSERT INTO goal_steps (task_id, goal_id) VALUES (?, ?)", (task_id, goal_id)
        )
