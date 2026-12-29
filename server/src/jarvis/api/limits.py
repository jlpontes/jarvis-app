"""Um teto para o corpo das requisições, antes de qualquer leitura.

O FastAPI lê o corpo inteiro antes de conferir o login: sem teto, qualquer aparelho que alcance a
porta poderia encher a memória.
"""

from collections.abc import Collection
from contextlib import suppress

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from jarvis.api.errors import error_json

SMALL = 1_000_000  # uma ação comum tem poucos kB
LARGE = 12_000_000  # um arquivo de 8 MB em base64, com folga


class _TooBig(Exception):
    pass


class BodyLimit:
    def __init__(self, app: ASGIApp, large: Collection[str]) -> None:
        self._app = app
        self._large = frozenset(large)  # as rotas que recebem arquivo

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        limit = LARGE if scope["path"] in self._large else SMALL
        length = dict(scope["headers"]).get(b"content-length", b"")
        refusal = error_json(413, "O que você enviou é grande demais.", {"Connection": "close"})
        if length.isdigit() and int(length) > limit:
            await refusal(scope, receive, send)
            return
        got = 0
        over = started = False

        async def counted() -> Message:
            nonlocal got, over
            message = await receive()
            got += len(message.get("body", b""))
            if got > limit:  # sem Content-Length, ou com um falso
                over = True
                raise _TooBig
            return message

        async def guarded(message: Message) -> None:
            nonlocal started
            if over:  # o que quer que a rota responda, o motivo é o tamanho
                return
            started = True
            await send(message)

        with suppress(_TooBig):
            await self._app(scope, counted, guarded)
        if over and not started:
            await refusal(scope, receive, send)
