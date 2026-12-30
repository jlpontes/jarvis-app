"""O que o Jarvis está fazendo agora, e o pedido de parar. Só na memória: acabou, some."""

import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager

from jarvis.assistant.models import Working, WorkStep


class Stopped(Exception):
    """A pessoa pediu para parar."""


class Stop:
    """O pedido de parar chega por outra requisição, em outra thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._asked = False
        self._hang_up: Callable[[], None] | None = None

    @property
    def asked(self) -> bool:
        with self._lock:
            return self._asked

    def ask(self) -> None:
        with self._lock:
            self._asked = True
            if self._hang_up is not None:
                self._hang_up()

    def check(self) -> None:
        if self.asked:
            raise Stopped

    @contextmanager
    def during(self, hang_up: Callable[[], None]) -> Generator[None]:
        """Enquanto espera algo demorado: `hang_up` interrompe a espera na hora."""
        with self._lock:
            if self._asked:
                raise Stopped
            self._hang_up = hang_up
        try:
            yield
        finally:
            with self._lock:
                self._hang_up = None


class Progress:
    """Uma pergunta em andamento."""

    def __init__(self, turn_id: int, text: str) -> None:
        self.turn_id = turn_id
        self.stop = Stop()
        self._text = text
        self._steps: tuple[WorkStep, ...] = ()

    def add(self, text: str, *, ok: bool = True, waiting: bool = False) -> None:
        # Uma tupla nova a cada passo: quem lê em outra thread nunca vê a lista pela metade.
        self._steps = (*self._steps, WorkStep(text=text, ok=ok, waiting=waiting))

    def view(self) -> Working:
        return Working(
            turn_id=self.turn_id,
            text=self._text,
            steps=list(self._steps),
            stopping=self.stop.asked,
        )


class Desk:
    """As perguntas em andamento, de qualquer aparelho."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: dict[int, Progress] = {}

    @contextmanager
    def working(self, turn_id: int, text: str) -> Generator[Progress]:
        progress = Progress(turn_id, text)
        with self._lock:
            self._open[turn_id] = progress
        try:
            yield progress
        finally:
            with self._lock:
                self._open.pop(turn_id, None)

    def view(self) -> list[Working]:
        with self._lock:
            return [progress.view() for progress in self._open.values()]

    def stop(self, turn_id: int | None = None) -> bool:
        """None = todas. False = não havia o que parar."""
        with self._lock:
            found = [p for p in self._open.values() if turn_id in (None, p.turn_id)]
        for progress in found:
            progress.stop.ask()
        return bool(found)
