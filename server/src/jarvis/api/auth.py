"""Login de um usuário só: cookie de sessão assinado (navegador) ou Bearer token (outros clientes).

O cookie guarda o instante do login e um número sorteado, assinados com HMAC-SHA256 e
JARVIS_SECRET_KEY. Ninguém consegue forjar sem a chave. Trocar a chave desloga todo mundo.
"""

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Literal

from fastapi import Request
from fastapi import Response as HttpResponse

from jarvis.api.errors import ApiError
from jarvis.api.sessions import EndedSessions
from jarvis.core.config import Settings

COOKIE_NAME = "jarvis_session"
SESSION_SECONDS = 30 * 24 * 3600  # 30 dias
RENEW_AFTER_SECONDS = 24 * 3600  # renova o cookie no máximo uma vez por dia
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 15 * 60
CLOCK_SLACK = 2  # depois de "sair de todos", o login novo nasce um segundo à frente

type AuthMethod = Literal["session", "token"]


def _equal(a: str, b: str) -> bool:
    """Comparação em tempo constante (não vaza, pelo tempo, quantos caracteres batem)."""
    return hmac.compare_digest(a.encode(), b.encode())


class SessionSigner:
    def __init__(self, secret_key: str) -> None:
        self._key = secret_key.encode()

    def _signature(self, payload: str) -> str:
        digest = hmac.new(self._key, f"jarvis-session:{payload}".encode(), hashlib.sha256)
        return base64.urlsafe_b64encode(digest.digest()).decode().rstrip("=")

    def sign(self, issued_at: int) -> str:
        # O número sorteado separa dois logins no mesmo segundo: sair de um não derruba o outro.
        payload = f"{issued_at}.{secrets.token_urlsafe(9)}"
        return f"{payload}.{self._signature(payload)}"

    def issued_at(self, cookie: str, now: int) -> int | None:
        """Instante do login se o cookie é válido e não expirou; senão None."""
        payload, _, signature = cookie.rpartition(".")
        issued_text = payload.partition(".")[0]  # até a 1.0.35, o cookie era só o instante
        if not issued_text.isascii() or not issued_text.isdigit():
            return None
        issued_at = int(issued_text)
        if not _equal(signature, self._signature(payload)):
            return None
        if not (-CLOCK_SLACK <= now - issued_at < SESSION_SECONDS):
            return None
        return issued_at


class LoginLimiter:
    """No máximo MAX_FAILURES tentativas erradas por IP a cada FAILURE_WINDOW_SECONDS."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._clock = clock

    def _recent(self, ip: str) -> deque[float]:
        now = self._clock()
        failures = self._failures.setdefault(ip, deque())
        while failures and now - failures[0] >= FAILURE_WINDOW_SECONDS:
            failures.popleft()
        return failures

    def retry_after(self, ip: str) -> int | None:
        """Segundos até poder tentar de novo, ou None se pode tentar agora."""
        with self._lock:
            failures = self._recent(ip)
            if len(failures) < MAX_FAILURES:
                return None
            return int(FAILURE_WINDOW_SECONDS - (self._clock() - failures[0])) + 1

    def fail(self, ip: str) -> None:
        with self._lock:
            self._recent(ip).append(self._clock())

    def reset(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)


class Auth:
    def __init__(self, settings: Settings, clock: Callable[[], float] = time.time) -> None:
        self._password = settings.password.get_secret_value() if settings.password else ""
        self._token = settings.api_token.get_secret_value() if settings.api_token else ""
        secret_key = settings.secret_key.get_secret_value() if settings.secret_key else ""
        # Sem chave (só em dev mal configurado): nenhuma sessão é válida.
        self._signer = SessionSigner(secret_key) if secret_key else None
        self._secure = settings.use_secure_cookie
        self._clock = clock
        self.limiter = LoginLimiter()
        self._ended = EndedSessions(settings.db_path, SESSION_SECONDS)

    def load(self) -> None:
        """Uma vez, na subida: as sessões que já foram encerradas."""
        self._ended.load(self._now())

    def _now(self) -> int:
        return int(self._clock())

    def check_password(self, password: str) -> bool:
        return bool(self._password) and _equal(password, self._password)

    def start_session(self, response: HttpResponse) -> None:
        if self._signer is None:
            raise ApiError(500, "JARVIS_SECRET_KEY não está configurada no servidor.")
        response.set_cookie(
            COOKIE_NAME,
            self._signer.sign(max(self._now(), self._ended.valid_from)),
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="lax",
            secure=self._secure,
            path="/",
        )

    def _session(self, request: Request) -> tuple[str, int] | None:
        """O cookie e o instante do login, se a sessão ainda vale."""
        cookie = request.cookies.get(COOKIE_NAME)
        if not cookie or self._signer is None:
            return None
        issued_at = self._signer.issued_at(cookie, self._now())
        if issued_at is None or self._ended.has(cookie, issued_at):
            return None
        return cookie, issued_at

    def end_all_sessions(self, response: HttpResponse) -> None:
        self._ended.end_all(self._now())
        self._forget(response)

    def end_session(self, request: Request, response: HttpResponse) -> None:
        if session := self._session(request):
            self._ended.end(session[0], self._now())
        self._forget(response)

    def _forget(self, response: HttpResponse) -> None:
        response.delete_cookie(
            COOKIE_NAME, httponly=True, samesite="lax", secure=self._secure, path="/"
        )

    def authenticate(self, request: Request, response: HttpResponse) -> AuthMethod:
        """Dependência das rotas protegidas: devolve como a pessoa entrou, ou 401."""
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() == "bearer" and token:
            if self._token and _equal(token.strip(), self._token):
                return "token"
            raise ApiError(401, "Token inválido.", {"WWW-Authenticate": "Bearer"})

        if session := self._session(request):
            if self._now() - session[1] >= RENEW_AFTER_SECONDS:
                self.start_session(response)  # renova: mais 30 dias a partir de agora
            return "session"
        raise ApiError(401, "Faça login para continuar.")
