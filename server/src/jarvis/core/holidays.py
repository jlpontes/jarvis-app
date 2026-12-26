"""Feriados nacionais, calculados sem internet. Inclui o Carnaval, que é ponto facultativo."""

from datetime import date, timedelta
from functools import cache

_FIXED = {
    (1, 1): "Confraternização Universal",
    (4, 21): "Tiradentes",
    (5, 1): "Dia do Trabalho",
    (9, 7): "Independência",
    (10, 12): "Nossa Senhora Aparecida",
    (11, 2): "Finados",
    (11, 15): "Proclamação da República",
    (11, 20): "Consciência Negra",
    (12, 25): "Natal",
}
_FROM_EASTER = {-48: "Carnaval", -47: "Carnaval", -2: "Sexta-feira Santa", 60: "Corpus Christi"}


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
def _holidays(year: int) -> dict[date, str]:
    easter = _easter(year)
    return {date(year, month, day): name for (month, day), name in _FIXED.items()} | {
        easter + timedelta(days=days): name for days, name in _FROM_EASTER.items()
    }


def holiday(day: date) -> str | None:
    """O nome do feriado, ou None."""
    return _holidays(day.year).get(day)
