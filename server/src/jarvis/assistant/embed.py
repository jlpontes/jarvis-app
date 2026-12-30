"""O sentido dos textos, pelo Ollama deste computador. Só a biblioteca padrão, como na conversa."""

import json
import logging
import time
from collections.abc import Sequence
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Any
from urllib.parse import urlsplit

from jarvis.core.embedder import Vector
from jarvis.core.errors import JarvisError

log = logging.getLogger(__name__)

REST = 10 * 60  # segundos sem insistir depois de uma falha
# O embeddinggemma foi treinado com estes começos: sem eles, acha menos.
_TEXT = "title: none | text: "
_QUESTION = "task: search result | query: "


class OllamaEmbedder:
    def __init__(self, url: str, model: str, timeout: float = 60) -> None:
        parts = urlsplit(url.rstrip("/") + "/api/embed")
        self._connection = HTTPSConnection if parts.scheme == "https" else HTTPConnection
        self._host = parts.netloc
        self._path = parts.path
        self._timeout = timeout
        self._rest_until = 0.0
        self.name = model
        self.ready = False

    def texts(self, texts: Sequence[str]) -> list[Vector]:
        return self._ask([_TEXT + text for text in texts])

    def question(self, text: str) -> Vector:
        return self._ask([_QUESTION + text])[0]

    def _ask(self, texts: list[str]) -> list[Vector]:
        if time.monotonic() < self._rest_until:
            raise JarvisError("A busca pelo sentido está desligada.")
        # Só no processador: na placa de vídeo, ele poderia tirar de lá a IA da conversa.
        body = {"model": self.name, "input": texts, "options": {"num_gpu": 0}}
        connection = self._connection(self._host, timeout=self._timeout)
        try:
            headers = {"content-type": "application/json"}
            connection.request("POST", self._path, json.dumps(body).encode(), headers)
            response = connection.getresponse()
            content = response.read()
            if response.status != 200:
                raise ValueError(f"{response.status}: {content[:200]!r}")
            answer: dict[str, Any] = json.loads(content)
            vectors: list[Vector] = answer["embeddings"]
            if len(vectors) != len(texts):
                raise ValueError("faltou resposta para algum texto")
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            self.ready = False
            self._rest_until = time.monotonic() + REST
            log.warning("A busca pelo sentido parou por %d min: %r", REST // 60, exc)
            raise JarvisError("A busca pelo sentido está desligada.") from exc
        finally:
            connection.close()
        self.ready = True
        return vectors
