"""Cabeçalhos que limitam o que uma página do Jarvis pode fazer no navegador."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Só código e dados do próprio Jarvis. Um texto malicioso (de um calendário, por exemplo) que
# escapasse para dentro da página não conseguiria rodar nem mandar nada para fora.
_CONTENT = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' data:",
        "style-src 'self' 'unsafe-inline'",  # posições calculadas pelos menus e painéis
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
_DOCS = ("/docs", "/redoc")  # o Swagger vem de um CDN


class SecurityHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    headers[name] = value
                if not scope["path"].startswith(_DOCS):
                    headers["Content-Security-Policy"] = _CONTENT
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"  # dados pessoais fora do cache
            await send(message)

        await self._app(scope, receive, with_headers)
