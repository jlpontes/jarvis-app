"""As sessões encerradas antes da hora. O cookie é só um número assinado: sair no navegador não
impede quem tenha uma cópia dele. Aqui fica o que não vale mais."""

import hashlib
from pathlib import Path

from jarvis.core.database import Database

# NUNCA editar uma versão publicada: criar a próxima.
V1 = """
CREATE TABLE ended_sessions (
    id      TEXT    PRIMARY KEY,  -- hash do cookie, ou 'todas'
    at      INTEGER NOT NULL      -- quando saiu; em 'todas', o que veio antes disso não vale
);
"""
_ALL = "todas"


class EndedSessions:
    def __init__(self, db_path: Path, lifetime: int) -> None:
        self._db_path = db_path
        self._lifetime = lifetime
        self._ended: set[str] = set()
        self.valid_from = 0

    def load(self, now: int) -> None:
        with Database.open(self._db_path) as db:
            db.migrate("sessoes", 1, V1)
            with db.transaction():  # o cookie já venceu sozinho
                db.execute(
                    "DELETE FROM ended_sessions WHERE id <> ? AND at < ?",
                    (_ALL, now - self._lifetime),
                )
            rows = {row["id"]: row["at"] for row in db.query("SELECT * FROM ended_sessions")}
        self.valid_from = rows.pop(_ALL, 0)
        self._ended = set(rows)

    @staticmethod
    def _key(cookie: str) -> str:
        return hashlib.sha256(cookie.encode()).hexdigest()

    def _put(self, key: str, at: int) -> None:
        with Database.open(self._db_path) as db, db.transaction():
            db.execute("INSERT OR REPLACE INTO ended_sessions (id, at) VALUES (?, ?)", (key, at))

    def has(self, cookie: str, issued_at: int) -> bool:
        return issued_at < self.valid_from or self._key(cookie) in self._ended

    def end(self, cookie: str, now: int) -> None:
        self._put(self._key(cookie), now)
        self._ended.add(self._key(cookie))

    def end_all(self, now: int) -> None:
        self._put(_ALL, now + 1)  # inclui quem entrou neste mesmo segundo
        self.valid_from = now + 1
