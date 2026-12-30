"""Todo o SQL da busca pelo sentido mora aqui."""

import struct
from collections.abc import Iterable, Mapping

from jarvis.core.database import Database
from jarvis.core.embedder import Vector


# "e": 2 bytes por número. A precisão perdida não muda a ordem dos achados, e o backup agradece.
def _pack(vector: Vector) -> bytes:
    return struct.pack(f"<{len(vector)}e", *vector)


def _unpack(blob: bytes) -> Vector:
    return struct.unpack(f"<{len(blob) // 2}e", blob)


class VectorRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def known(self) -> set[str]:
        return {row["hash"] for row in self._db.query("SELECT hash FROM search_vectors")}

    def all(self) -> dict[str, Vector]:
        rows = self._db.query("SELECT hash, vector FROM search_vectors")
        return {row["hash"]: _unpack(row["vector"]) for row in rows}

    def add(self, vectors: Mapping[str, Vector]) -> None:
        with self._db.transaction():
            for key, vector in vectors.items():
                self._db.execute(
                    "INSERT OR REPLACE INTO search_vectors (hash, vector) VALUES (?, ?)",
                    (key, _pack(vector)),
                )

    def remove(self, keys: Iterable[str]) -> None:
        with self._db.transaction():
            for key in keys:
                self._db.execute("DELETE FROM search_vectors WHERE hash = ?", (key,))
