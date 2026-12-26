"""O CDI: taxa oficial do Banco Central e os dias em que ele rende.

O pedido ao Banco Central leva só datas. Nada da pessoa sai do computador.
"""

import json
import urllib.request
from collections.abc import Callable
from datetime import date
from typing import Any

from jarvis.core.errors import JarvisError
from jarvis.core.holidays import holiday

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


def is_business_day(day: date) -> bool:
    return day.weekday() < 5 and holiday(day) is None
