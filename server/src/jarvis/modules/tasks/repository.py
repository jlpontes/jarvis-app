"""Todo o SQL do módulo de tarefas mora aqui (equivale a TaskRepository do C++)."""

import sqlite3
from collections.abc import Sequence
from datetime import UTC, date, datetime

from jarvis.core.database import Database, has_words
from jarvis.modules.tasks.models import Priority, Task, TaskFilter

_COLUMNS = "id, title, due_date, due_time, priority, done, created_at, done_at, repeat"

# Ordem da lista: pendentes antes de concluídas; atrasadas primeiro; prioridade alta → baixa;
# prazo mais próximo primeiro (sem prazo por último); hora; depois a ordem de criação.
_ORDER = """
ORDER BY done,
         CASE WHEN done = 0 AND due_date < ? THEN 0 ELSE 1 END,
         CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
         due_date IS NULL,
         due_date,
         due_time IS NULL,
         due_time,
         id
"""


def to_db_timestamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _from_db_timestamp(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _from_row(row: sqlite3.Row) -> Task:
    created_at = _from_db_timestamp(row["created_at"])
    assert created_at is not None
    return Task(
        id=row["id"],
        title=row["title"],
        due_date=date.fromisoformat(row["due_date"]) if row["due_date"] else None,
        due_time=row["due_time"],
        priority=Priority(row["priority"]),
        done=bool(row["done"]),
        created_at=created_at,
        done_at=_from_db_timestamp(row["done_at"]),
        repeat=row["repeat"],
    )


class TaskRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def add(
        self,
        title: str,
        due_date: date | None,
        priority: Priority,
        now: datetime,
        due_time: str | None = None,
        repeat: str | None = None,
        after_id: int | None = None,
    ) -> Task:
        with self._db.transaction():
            cursor = self._db.execute(
                "INSERT INTO tasks (title, due_date, due_time, priority, created_at, due_set_at,"
                " repeat, after_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    title,
                    due_date.isoformat() if due_date else None,
                    due_time,
                    priority,
                    to_db_timestamp(now),
                    to_db_timestamp(now),
                    repeat,
                    after_id,
                ),
            )
        task = self.find(int(cursor.lastrowid or 0))
        assert task is not None
        return task

    def find(self, task_id: int) -> Task | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM tasks WHERE id = ?", (task_id,))
        return _from_row(row) if row is not None else None

    def several(self, task_ids: Sequence[int]) -> Sequence[Task]:
        """As que ainda existem, na ordem dos números."""
        marks = ", ".join("?" for _ in task_ids)
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM tasks WHERE id IN ({marks}) ORDER BY id", tuple(task_ids)
        )
        return [_from_row(row) for row in rows]

    def list(self, filter: TaskFilter, today: date) -> list[Task]:
        today_text = today.isoformat()
        if filter is TaskFilter.all:
            rows = self._db.query(f"SELECT {_COLUMNS} FROM tasks {_ORDER}", (today_text,))
        elif filter is TaskFilter.today:
            rows = self._db.query(
                f"SELECT {_COLUMNS} FROM tasks WHERE done = 0 AND due_date <= ? {_ORDER}",
                (today_text, today_text),
            )
        else:
            rows = self._db.query(
                f"SELECT {_COLUMNS} FROM tasks WHERE done = 0 {_ORDER}", (today_text,)
            )
        return [_from_row(row) for row in rows]

    def done_between(self, start: datetime, end: datetime) -> int:
        """Quantas foram concluídas de `start` até antes de `end`."""
        row = self._db.query_one(
            "SELECT COUNT(*) FROM tasks WHERE done = 1 AND done_at >= ? AND done_at < ?",
            (to_db_timestamp(start), to_db_timestamp(end)),
        )
        return int(row[0]) if row is not None else 0

    def done_moments(self) -> Sequence[datetime]:
        """Quando cada tarefa concluída foi concluída."""
        rows = self._db.query(
            "SELECT done_at FROM tasks WHERE done = 1 AND done_at IS NOT NULL ORDER BY done_at"
        )
        return [datetime.fromisoformat(row["done_at"]) for row in rows]

    def with_time(self, first: date, last: date) -> list[tuple[Task, datetime]]:
        """Pendentes com hora marcada entre os dois dias, e quando essa hora foi escolhida."""
        rows = self._db.query(
            f"SELECT {_COLUMNS}, COALESCE(due_set_at, created_at) AS chosen_at FROM tasks"
            " WHERE done = 0 AND due_time IS NOT NULL"
            " AND due_date BETWEEN ? AND ? ORDER BY due_date, due_time, id",
            (first.isoformat(), last.isoformat()),
        )
        return [(_from_row(row), datetime.fromisoformat(row["chosen_at"])) for row in rows]

    def search(self, words: Sequence[str], limit: int) -> Sequence[Task]:
        """As que têm todas as palavras: pendentes antes, depois as mais novas."""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM tasks WHERE {has_words('title', words)}"
            " ORDER BY done, id DESC LIMIT ?",
            (*words, limit),
        )
        return [_from_row(row) for row in rows]

    def set_done(self, task_id: int, done_at: datetime | None) -> None:
        """done_at preenchido = concluir; None = reabrir."""
        with self._db.transaction():
            self._db.execute(
                "UPDATE tasks SET done = ?, done_at = ? WHERE id = ?",
                (
                    1 if done_at else 0,
                    to_db_timestamp(done_at) if done_at else None,
                    task_id,
                ),
            )

    def born_from(self, task_id: int) -> Task | None:
        """A tarefa que nasceu quando esta, que se repete, foi concluída."""
        row = self._db.query_one(
            f"SELECT {_COLUMNS} FROM tasks WHERE after_id = ? ORDER BY id DESC LIMIT 1", (task_id,)
        )
        return _from_row(row) if row is not None else None

    def set_repeat(self, task_id: int, repeat: str | None) -> None:
        self._db.execute("UPDATE tasks SET repeat = ? WHERE id = ?", (repeat, task_id))

    def update(
        self,
        task_id: int,
        *,
        title: str | None = None,
        due_date: date | None = None,
        priority: Priority | None = None,
        due_time: str | None = None,
        set_due: datetime | None = None,
    ) -> None:
        """Atualiza só o que foi passado. Com `set_due` (agora), grava prazo e hora, até None."""
        with self._db.transaction():
            if title is not None:
                self._db.execute("UPDATE tasks SET title = ? WHERE id = ?", (title, task_id))
            if priority is not None:
                self._db.execute("UPDATE tasks SET priority = ? WHERE id = ?", (priority, task_id))
            if set_due:
                self._db.execute(
                    "UPDATE tasks SET due_date = ?, due_time = ?, due_set_at = ? WHERE id = ?",
                    (
                        due_date.isoformat() if due_date else None,
                        due_time,
                        to_db_timestamp(set_due),
                        task_id,
                    ),
                )

    def remove(self, task_id: int) -> bool:
        with self._db.transaction():
            # Quem nasceu desta passa a ter nascido da anterior: reabrir ainda a encontra.
            self._db.execute(
                "UPDATE tasks SET after_id = (SELECT after_id FROM tasks WHERE id = ?)"
                " WHERE after_id = ?",
                (task_id, task_id),
            )
            cursor = self._db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0

    def import_task(
        self,
        source: str,
        source_id: int,
        title: str,
        done: bool,
        created_at: datetime,
        done_at: datetime | None,
    ) -> bool:
        """Insere uma tarefa vinda de outra fonte. False se essa (fonte, id) já foi importada."""
        with self._db.transaction():
            already = self._db.query_one(
                "SELECT 1 FROM task_imports WHERE source = ? AND source_id = ?",
                (source, source_id),
            )
            if already is not None:
                return False
            cursor = self._db.execute(
                "INSERT INTO tasks (title, priority, done, created_at, done_at)"
                " VALUES (?, 'medium', ?, ?, ?)",
                (
                    title,
                    1 if done else 0,
                    to_db_timestamp(created_at),
                    to_db_timestamp(done_at) if done_at else None,
                ),
            )
            self._db.execute(
                "INSERT INTO task_imports (source, source_id, task_id) VALUES (?, ?, ?)",
                (source, source_id, cursor.lastrowid),
            )
        return True
