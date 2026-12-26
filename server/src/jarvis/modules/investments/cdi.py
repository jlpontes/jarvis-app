"""O CDI: taxa oficial do Banco Central e os dias em que ele rende.

O pedido ao Banco Central leva só datas. Nada da pessoa sai do computador.
"""

import json
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from functools import cache
from typing import Any

from jarvis.core.errors import JarvisError

type Fetch = Callable[[date, date], dict[date, int]]

# Série 4389: CDI anualizado, base 252 dias úteis.
_URL = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4389/dados"
    "?formato=json&dataInicial={start:%d/%m/%Y}&dataFinal={end:%d/%m/%Y}"
)
MAX_BYTES = 2_000_000
MAX_RATE = 100_00  # acima de 100% ao ano, o arquivo está errado


def fetch(start: date, end: date) -> dict[date, int]:
    request = urllib.request.Request(
        _URL.format(start=start, end=end), headers={"user-agent": "rates-client"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return parse(response.read(MAX_BYTES))
    except OSError, ValueError:
        raise JarvisError("Sem resposta do Banco Central.") from None


def parse(body: bytes) -> dict[date, int]:
    """[{"data": "23/12/2026", "valor": "13.65"}] → {2026-12-23: 1365}."""
    rows: list[dict[str, Any]] = json.loads(body)
    rates: dict[date, int] = {}
    for row in rows:
        day, month, year = str(row["data"]).split("/")
        rate = round(float(row["valor"]) * 100)
        if 0 < rate <= MAX_RATE:
            rates[date(int(year), int(month), int(day))] = rate
    return rates


def _easter(year: int) -> date:
    """Algoritmo anônimo gregoriano."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


@cache
def _holidays(year: int) -> frozenset[date]:
    """Feriados nacionais dos bancos."""
    fixed = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    moving = [-48, -47, -2, 60]  # Carnaval (segunda e terça), Sexta-feira Santa, Corpus Christi
    return frozenset(
        [date(year, month, day) for month, day in fixed]
        + [_easter(year) + timedelta(days=days) for days in moving]
    )


def is_business_day(day: date) -> bool:
    return day.weekday() < 5 and day not in _holidays(day.year)
