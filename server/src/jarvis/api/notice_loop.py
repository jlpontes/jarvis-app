"""O relógio dos avisos: uma thread que, de tempos em tempos, pergunta "tem algo para avisar?"."""

import logging
import threading
from pathlib import Path
from zoneinfo import ZoneInfo

from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.modules.notices.module import NoticesModule

log = logging.getLogger(__name__)

INTERVAL_SECONDS = 20


class NoticeLoop:
    def __init__(
        self, module: NoticesModule, db_path: Path, tz: ZoneInfo, interval: float = INTERVAL_SECONDS
    ) -> None:
        self._module = module
        self._db_path = db_path
        self._tz = tz
        self._interval = interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="avisos", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=15)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                with Database.open(self._db_path) as db:
                    self._module.deliver_due(Context.create(db, self._tz))
            except Exception:  # um erro não pode calar os próximos avisos
                log.exception("Falha ao verificar os avisos")
            self._stop.wait(self._interval)
