"""Fala com o modelo de IA. Só a biblioteca padrão: o Ollama é uma API HTTP simples."""

import json
import logging
import re
import socket
import threading
from contextlib import suppress
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Any, Protocol, cast
from urllib.parse import urlsplit

from jarvis.assistant.progress import Stop
from jarvis.core.errors import JarvisError

log = logging.getLogger(__name__)

CONTEXT = 16384  # tokens; instruções e ferramentas já usam uns 10 mil
NEARLY_FULL = CONTEXT - 1500
KEEP_ALIVE = "15m"  # depois disso o Ollama libera a memória do Mac

type Message = dict[str, Any]
type Tool = dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ModelReply:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list[ToolCall])


class ChatModel(Protocol):
    """O que o assistente precisa de uma IA. Nos testes, uma versão falsa cumpre este contrato."""

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        """`stop` interrompe no meio: a espera acaba na hora, com `Stopped`."""
        ...

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        """Lê uma imagem (base64) e responde no formato pedido."""
        ...


def _parse_calls(raw: object) -> list[ToolCall]:
    calls: list[ToolCall] = []
    for item in cast(list[Any], raw) if isinstance(raw, list) else []:
        function = item.get("function") if isinstance(item, dict) else None  # pyright: ignore
        if not isinstance(function, dict):
            continue
        function = cast(dict[str, Any], function)
        arguments = function.get("arguments")
        if isinstance(arguments, str):  # alguns modelos mandam o JSON como texto
            try:
                arguments = json.loads(arguments)
            except ValueError:
                arguments = {}
        name = str(function.get("name", ""))
        calls.append(
            ToolCall(name, cast(dict[str, Any], arguments) if isinstance(arguments, dict) else {})
        )
    return calls


_LEAK = re.compile(r"^\s*thought\s*\n", re.I)  # às vezes o marcador do raciocínio escapa
_BOLD = re.compile(r"\*\*(.+?)\*\*")  # a tela mostra o texto como veio
# "revisao_anotar{text:...}" como resposta: a chamada saiu no lugar errado, e o Ollama não a viu.
_RAW_CALL = re.compile(r"<\||^\s*(?:call:)?[a-z]+_[a-z_]+\s*\{")
_FORMAT_NUDGE = "[Sistema: chame a ferramenta no formato certo.]"

# Sem isto, 6 de 8 leituras de imagem terminaram em espaços sem fim, até o limite (medido).
_ONE_LINE = "Responda só com o JSON, em uma única linha, sem espaços extras."


class _BadOutput(Exception):
    """O Ollama recebeu do modelo algo que não conseguiu ler."""


def _hang_up(line: socket.socket) -> None:
    """Acorda quem está esperando a resposta. O Ollama percebe e para de gerar."""
    with suppress(OSError):  # já tinha terminado
        line.shutdown(socket.SHUT_RDWR)


class OllamaModel:
    def __init__(self, url: str, model: str, timeout: float = 90) -> None:
        parts = urlsplit(url.rstrip("/") + "/api/chat")
        self._connection = HTTPSConnection if parts.scheme == "https" else HTTPConnection
        self._host = parts.netloc
        self._path = parts.path
        self._model = model
        self._timeout = timeout

    def _post(self, body: dict[str, Any], stop: Stop | None = None) -> dict[str, Any]:
        stop = stop or Stop()
        connection = self._connection(self._host, timeout=self._timeout)
        try:
            connection.connect()
            line = connection.sock  # o http.client o solta antes de terminar de ler
            with stop.during(lambda: _hang_up(line)):
                headers = {"content-type": "application/json", "connection": "close"}
                connection.request("POST", self._path, json.dumps(body).encode(), headers)
                response = connection.getresponse()
                status, content = response.status, response.read()
            if status == 200:
                return cast(dict[str, Any], json.loads(content))
        except TimeoutError as exc:
            raise JarvisError("A IA local demorou demais para responder. Tente de novo.") from exc
        except (OSError, HTTPException, ValueError) as exc:
            stop.check()  # fomos nós que desligamos
            log.warning("Ollama inacessível: %r", exc)
            raise JarvisError(
                "Não consegui falar com a IA local. O Ollama está ligado? "
                "Tente: brew services start ollama"
            ) from exc
        finally:
            connection.close()
        log.warning("Ollama respondeu %s: %s", status, content[:500])
        if status == 404:
            raise JarvisError(
                f"O modelo {self._model} não está instalado. Rode: ollama pull {self._model}"
            )
        if status == 500:
            raise _BadOutput
        raise JarvisError("A IA local respondeu com erro. Veja o log do Jarvis.")

    def _post_until_readable(
        self, body: dict[str, Any], stop: Stop | None = None
    ) -> dict[str, Any]:
        """Às vezes o modelo escreve uma chamada torta e o Ollama não a entende (erro 500).

        Repetir igual, ou só com mais variação, falha de novo na metade das vezes. Um lembrete no
        fim da conversa resolveu todos os casos medidos.
        """
        nudged = [*body["messages"], {"role": "user", "content": _FORMAT_NUDGE}]
        for messages, temperature in ((body["messages"], 0.1), (nudged, 0.1), (nudged, 0.6)):
            options = {**body["options"], "temperature": temperature}
            try:
                payload = self._post({**body, "messages": messages, "options": options}, stop)
            except _BadOutput:
                continue
            message: dict[str, Any] = payload.get("message") or {}
            if message.get("tool_calls") or not _RAW_CALL.search(str(message.get("content") or "")):
                return payload
            log.warning("A IA escreveu uma chamada como se fosse a resposta.")
        raise JarvisError("A IA local respondeu com erro. Veja o log do Jarvis.")

    def prepare(self) -> None:
        """Pede ao Ollama para carregar o modelo, sem esperar nem reclamar."""

        def load() -> None:
            try:
                self._post({"model": self._model, "messages": [], "keep_alive": KEEP_ALIVE})
            except JarvisError, _BadOutput:
                log.info("A IA local não carregou antes da hora.")

        threading.Thread(target=load, name="ollama", daemon=True).start()

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "think": False,  # pensar em voz alta deixa a resposta lenta e não ajudou aqui
            "keep_alive": KEEP_ALIVE,
            # num_predict: às vezes o modelo entra em repetição; sem limite, só para no timeout.
            "options": {"num_ctx": CONTEXT, "num_predict": 800},
        }
        payload = self._post_until_readable(body, stop)
        used = payload.get("prompt_eval_count")
        if isinstance(used, int) and used > NEARLY_FULL:
            # Acima do limite, o Ollama corta o começo da conversa sem avisar.
            log.warning("A conversa ocupa %d de %d tokens da IA.", used, CONTEXT)
        message: dict[str, Any] = payload.get("message") or {}
        return ModelReply(
            text=_BOLD.sub(r"\1", _LEAK.sub("", str(message.get("content") or ""))).strip(),
            tool_calls=_parse_calls(message.get("tool_calls")),
        )

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        content = f"{prompt}\n{_ONE_LINE}"
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "user", "content": content, "images": [image]}],
            "format": schema,
            "stream": False,
            "think": False,
            "keep_alive": KEEP_ALIVE,
        }
        for temperature in (0, 0.4):
            # O mesmo num_ctx da conversa: outro valor faria o Ollama carregar o modelo de novo.
            options = {"num_ctx": CONTEXT, "num_predict": limit, "temperature": temperature}
            try:
                message: dict[str, Any] = self._post({**body, "options": options})["message"]
                answer = json.loads(message["content"])
            except _BadOutput, KeyError, TypeError, ValueError:
                continue
            if isinstance(answer, dict):
                return cast(dict[str, Any], answer)
        raise JarvisError("A IA local não conseguiu ler esta imagem.")
