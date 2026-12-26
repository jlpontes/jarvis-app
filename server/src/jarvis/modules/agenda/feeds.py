"""Calendários assinados: baixa o arquivo iCal e entende os eventos. Só leitura.

O endereço é um segredo (quem o tem lê o calendário): nunca vai para log, erro ou tela.
"""

import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar

from jarvis.core.errors import JarvisError
from jarvis.modules.agenda.models import Event

type Fetch = Callable[[str], bytes]

MAX_BYTES = 10_000_000
TIMEOUT_SECONDS = 20


class _OnlyHttps(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str):
        if not newurl.startswith("https://"):
            raise JarvisError("o endereço levou para uma página sem segurança")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str) -> bytes:
    url = url.replace("webcal://", "https://", 1)
    if not url.startswith("https://"):
        raise JarvisError("o endereço precisa começar com https://")
    request = urllib.request.Request(url, headers={"user-agent": "calendar-client"})
    try:
        opener = urllib.request.build_opener(_OnlyHttps)
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise JarvisError(f"o calendário respondeu com o erro {exc.code}") from None
    except OSError, ValueError:
        raise JarvisError("sem resposta do calendário") from None
    if len(body) > MAX_BYTES:
        raise JarvisError("o calendário é grande demais")
    return body


def _split(moment: date | datetime, tz: ZoneInfo) -> tuple[date, time | None]:
    if not isinstance(moment, datetime):
        return moment, None
    local = moment.astimezone(tz) if moment.tzinfo else moment  # sem fuso = hora local
    return local.date(), local.time()


def parse(name: str, body: bytes, start: date, end: date, tz: ZoneInfo) -> list[Event]:
    """Os eventos entre os dois dias, com as repetições abertas e uma entrada por dia."""
    try:
        calendar = Calendar.from_ical(body)
        found: list[Any] = recurring_ical_events.of(calendar, skip_bad_series=True).between(
            datetime.combine(start, time.min, tz),
            datetime.combine(end + timedelta(days=1), time.min, tz),
        )
    except Exception as exc:  # noqa: BLE001 (o arquivo vem de fora: qualquer defeito é o mesmo)
        raise JarvisError(f"o endereço não devolveu um calendário ({type(exc).__name__})") from None
    events: list[Event] = []
    for item in found:
        if str(item.get("STATUS", "")).upper() == "CANCELLED":
            continue
        first, starts = _split(item.start, tz)
        last, ends = _split(item.end, tz)
        # O fim de um evento de dia inteiro é o dia seguinte; meia-noite também não conta.
        if last > first and (ends is None or ends == time.min):
            last, ends = last - timedelta(days=1), None
        uid = str(item.get("UID", "")) or str(item.get("SUMMARY", ""))
        for offset in range((last - first).days + 1):
            day = first + timedelta(days=offset)
            if not start <= day <= end:
                continue
            begin = starts if day == first else None
            finish = ends if day == last and begin and ends and ends > begin else None
            events.append(
                Event(
                    key=f"{name}:{uid}:{first}:{day}",
                    id=None,
                    title=str(item.get("SUMMARY", "")).strip()[:200] or "Sem título",
                    date=day,
                    start_time=f"{begin:%H:%M}" if begin else None,
                    end_time=f"{finish:%H:%M}" if finish else None,
                    place=str(item.get("LOCATION", "")).strip()[:200] or None,
                    weekly=False,
                    until=None,
                    source=name,
                )
            )
    return events
