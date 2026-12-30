"""Os intervalos de um gráfico e o que dá para dizer deles sem inventar."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise

from jarvis.modules.evolution.models import ChartPoint, Period
from jarvis.modules.planning.plan import month_of, shift
from jarvis.modules.routine.plan import monday_of

_WEEKS = {Period.quarter: 13, Period.half: 26}
_MONTHS = 12


@dataclass(frozen=True)
class Bucket:
    start: date
    end: date


def buckets(period: Period, today: date) -> list[Bucket]:
    """Do mais antigo ao que contém hoje, que ainda não acabou."""
    if period is Period.year:
        firsts = [
            date.fromisoformat(f"{shift(month_of(today), -back)}-01")
            for back in range(_MONTHS - 1, -2, -1)
        ]
        return [Bucket(first, after - timedelta(days=1)) for first, after in pairwise(firsts)]
    last = monday_of(today)
    return [
        Bucket(start, start + timedelta(days=6))
        for start in (last - timedelta(weeks=n) for n in range(_WEEKS[period] - 1, -1, -1))
    ]


def averages(points: Sequence[ChartPoint], period: Period, show: Callable[[int], str]) -> list[str]:
    """A média dos últimos intervalos inteiros e, se houver, a dos anteriores a eles."""
    size = 3 if period is Period.year else 4
    noun, each = ("meses", "por mês") if period is Period.year else ("semanas", "por semana")
    whole = [p.value for p in points if p.value is not None and not p.open]
    if len(whole) < size:
        return []
    now = round(sum(whole[-size:]) / size)
    text = f"Média dos últimos {size} {noun} inteiros: {show(now)} {each}"
    if period is not Period.year:
        text = f"Média das últimas {size} {noun} inteiras: {show(now)} {each}"
    if len(whole) < 2 * size:
        return [f"{text}."]
    before = round(sum(whole[-2 * size : -size]) / size)
    earlier = "Nos" if period is Period.year else "Nas"
    return [f"{text}. {earlier} {size} anteriores: {show(before)}."]
