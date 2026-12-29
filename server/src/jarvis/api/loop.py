"""Um trabalho que se repete em segundo plano, numa thread, com o seu próprio banco aberto."""

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

from jarvis.core.activity import Source
from jarvis.core.database import Database
from jarvis.core.module import Context

log = logging.getLogger(__name__)


class Loop:
    def __init__(
        self, name: str, job: Callable[[Context], object], db_path: Path, tz: ZoneInfo, every: float
    ) -> None:
        self._name = name
        self._job = job
        self._db_path = db_path
        self._tz = tz
        self._every = every  # segundos
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=15)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                with Database.open(self._db_path) as db:
                    self._job(Context.create(db, self._tz, source=Source.auto))
            except Exception:  # um erro não pode parar as próximas voltas
                log.exception("Falha no trabalho de fundo: %s", self._name)
            self._stop.wait(self._every)
