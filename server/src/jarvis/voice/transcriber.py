"""Fala → texto com o Whisper, no próprio computador. Nenhum áudio é gravado nem sai daqui."""

import importlib
import importlib.util
import logging
import re
import threading
import time
from array import array
from pathlib import Path
from typing import Any, Protocol

from jarvis.core.errors import JarvisError
from jarvis.core.text import plain
from jarvis.voice.audio import MIN_LOUDNESS, RATE, loudness, read_wav

log = logging.getLogger(__name__)

IDLE_SECONDS = 15 * 60  # depois disso libera a memória do Mac (cerca de 700 MB)
MIN_SAMPLES = RATE * 11 // 10  # o Whisper se perde com menos de 1 segundo: completa com silêncio

# O que o Whisper inventa quando quase não há fala (aprendeu com legendas de vídeos).
_INVENTED = re.compile(
    r"legendas? (pela|por|da) .*|.*amara\.org.*|terima kasih|aplausos|musica"
    r"|obrigad[oa] por assistir|inscreva-se.*|ate a proxima|tchau,? tchau"
)


class Transcriber(Protocol):
    """O que a API precisa. Nos testes, uma versão falsa cumpre este contrato."""

    @property
    def available(self) -> bool: ...

    def prepare(self) -> None: ...

    def transcribe(self, wav: bytes, hint: str = "") -> str: ...


def clean(text: str) -> str:
    """Tira marcas como "[Música]" e o que o Whisper inventa no silêncio."""
    text = re.sub(r"[\[(*][^\])*]*[\])*]", " ", text)
    text = " ".join(text.split())
    return "" if _INVENTED.fullmatch(plain(text).strip(" .!?…")) else text


class WhisperTranscriber:
    """Carrega o modelo na primeira fala e o solta depois de um tempo sem uso."""

    def __init__(self, model_path: Path, idle_seconds: float = IDLE_SECONDS) -> None:
        self._path = model_path
        self._idle = idle_seconds
        self._lock = threading.Lock()  # o modelo atende uma fala por vez
        self._model: Any = None
        self._used = 0.0

    @property
    def available(self) -> bool:
        return self._path.is_file() and importlib.util.find_spec("pywhispercpp") is not None

    def _load(self) -> Any:
        """Chame com o lock na mão."""
        self._used = time.monotonic()
        if self._model is None:
            started = time.monotonic()
            module: Any = importlib.import_module("pywhispercpp.model")
            self._model = module.Model(
                str(self._path), print_progress=False, print_realtime=False, print_timestamps=False
            )
            log.info("Whisper carregado em %.1f s", time.monotonic() - started)
            self._watch()
        return self._model

    def _watch(self) -> None:
        timer = threading.Timer(self._idle, self._release)
        timer.daemon = True
        timer.start()

    def _release(self) -> None:
        with self._lock:
            if time.monotonic() - self._used >= self._idle:
                self._model = None
            else:
                self._watch()

    def prepare(self) -> None:
        """Carrega em segundo plano, enquanto a pessoa ainda está falando."""

        def load() -> None:
            with self._lock:
                try:
                    self._load()
                except Exception:  # a transcrição, logo depois, conta o erro para a pessoa
                    log.exception("Whisper não carregou")

        if self.available and self._model is None:
            threading.Thread(target=load, name="whisper", daemon=True).start()

    def transcribe(self, wav: bytes, hint: str = "") -> str:
        samples = read_wav(wav)
        if not self.available:
            raise JarvisError(
                "A voz não está instalada. Instale o Jarvis de novo (veja o runbook)."
            )
        if not samples or loudness(samples) < MIN_LOUDNESS:
            return ""
        with self._lock:
            try:
                return clean(self._run(samples, hint))
            except Exception as exc:
                log.exception("Whisper falhou")
                raise JarvisError("Não consegui transcrever. Tente de novo.") from exc

    def _run(self, samples: array[int], hint: str) -> str:
        numpy: Any = importlib.import_module("numpy")
        audio = numpy.asarray(samples, dtype=numpy.float32) / 32768
        if len(audio) < MIN_SAMPLES:
            audio = numpy.pad(audio, (0, MIN_SAMPLES - len(audio)))
        segments = self._load().transcribe(
            audio, language="pt", translate=False, no_context=True, initial_prompt=hint
        )
        return " ".join(segment.text for segment in segments)
