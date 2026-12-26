"""Tarefas que voltam: "toda segunda", "todo dia 5", "a cada 10 dias".

O texto em português é o próprio formato: `find_repeat` lê e `label` escreve sempre do mesmo jeito.
"""

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from jarvis.core.clock import NUMBER_WORDS
from jarvis.core.text import WEEKDAYS, listed, plain

_EVERY_DAY = tuple(range(7))
_WORK_DAYS = tuple(range(5))
_DAY = r"(?:segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo)s?(?:[- ]feiras?)?"
_COUNT = r"\d{1,3}|" + "|".join(NUMBER_WORDS)
_PATTERN = re.compile(
    r"\b(?:"
    r"todo\s+m[êe]s,?\s+(?:no\s+)?dia\s+(?P<inmonth>\d{1,2})(?![\d/:h])"
    r"|todo\s+dia\s+(?P<monthday>\d{1,2})(?![\d/:h])"
    r"|(?P<work>(?:todo\s+dia|todos\s+os\s+dias|dias)\s+[úu]te?is|todo\s+dia\s+[úu]til)"
    r"|(?P<daily>todos?\s+(?:os\s+)?dias?|diariamente"
    r"|toda\s+(?:manh[ãa]|tarde|noite)|todas\s+as\s+(?:manh[ãa]s|tardes|noites))"
    r"|(?P<week>toda\s+semana|semanalmente)"
    r"|(?P<month>todo\s+m[êe]s|mensalmente)"
    rf"|a\s+cada\s+(?P<count>{_COUNT})\s+(?P<unit>dias?|semanas?|m[êe]s(?:es)?)"
    rf"|(?:tod[ao]s?\s+(?:[ao]s\s+)?|(?:às|aos|nas|nos)\s+(?=\w+s\b))"
    rf"(?P<days>{_DAY}(?:\s*(?:,|\be\b)\s*(?:tod[ao]\s+|às\s+|aos\s+)?{_DAY})*)"
    # "De segunda a sexta".
    rf"|de\s+(?P<since>{_DAY})\s+(?:a|à|ate|até)\s+(?P<upto>{_DAY})"
    # "Academia segunda, quarta e sexta": mais de um dia também é toda semana.
    rf"|(?P<listed>{_DAY}(?:\s*(?:,|\be\b)\s*{_DAY})+)"
    r")\b",
    re.IGNORECASE,
)
_UNITS = {"d": 1, "s": 7, "m": 30}


def day_in(year: int, month: int, day: int) -> date:
    """O dia 31 cai no último dia dos meses curtos."""
    return date(year, month, min(day, monthrange(year, month)[1]))


@dataclass(frozen=True)
class Repeat:
    """Só um dos três: dias da semana, dia do mês, ou dias depois de concluída."""

    weekdays: tuple[int, ...] = ()
    monthday: int = 0
    after: int = 0

    @property
    def label(self) -> str:
        if self.after:
            return f"a cada {self.after} dias"
        if self.monthday:
            return f"todo dia {self.monthday}"
        if self.weekdays == _EVERY_DAY:
            return "todo dia"
        if self.weekdays == _WORK_DAYS:
            return "todo dia útil"
        names = [WEEKDAYS[d] for d in self.weekdays]
        every = "todo" if self.weekdays[0] > 4 else "toda"
        days = listed(names)
        return f"{every} {days}"

    def first(self, start: date) -> date:
        """A primeira vez, de `start` em diante."""
        if self.weekdays:
            return next(d for i in range(7) if (d := _plus(start, i)).weekday() in self.weekdays)
        if self.monthday:
            this = day_in(start.year, start.month, self.monthday)
            if this >= start:
                return this
            ahead = date(start.year, start.month, 1) + timedelta(days=32)
            return day_in(ahead.year, ahead.month, self.monthday)
        return start

    def next(self, due: date | None, done: date) -> date:
        """A próxima depois de concluída em `done`. Atrasou? As que passaram não se acumulam."""
        if self.after:
            return _plus(done, self.after)
        return self.first(_plus(max(self._meant(due or done), due or done, done), 1))

    def _meant(self, due: date) -> date:
        """De qual vez é esta, se a pessoa mudou o dia dela: a mais próxima. Sem isto, antecipar o
        aluguel do dia 5 para o dia 3 traria o do dia 5 de novo."""
        after = self.first(due)
        before = next((d for i in range(1, 32) if self.first(d := _plus(due, -i)) == d), None)
        return before if before and due - before < after - due else after


def _plus(day: date, days: int) -> date:
    return day + timedelta(days=days)


def find_repeat(text: str, base: date) -> tuple[Repeat, tuple[int, int]] | None:
    """A primeira repetição da frase e onde está. "Toda semana" usa o dia da semana de `base`."""
    for match in _PATTERN.finditer(text):
        found = _read(match, base)
        if found is not None:
            return found, match.span()
    return None


def _days(text: str) -> tuple[int, ...]:
    words = plain(text)
    return tuple(i for i, name in enumerate(WEEKDAYS) if plain(name) in words)


def _read(match: re.Match[str], base: date) -> Repeat | None:
    if number := match["inmonth"] or match["monthday"]:
        day = int(number)
        return Repeat(monthday=day) if 1 <= day <= 31 else None
    if match["work"]:
        return Repeat(weekdays=_WORK_DAYS)
    if match["daily"]:
        return Repeat(weekdays=_EVERY_DAY)
    if match["week"]:
        return Repeat(weekdays=(base.weekday(),))
    if match["month"]:
        return Repeat(monthday=base.day)
    if match["count"]:
        count = match["count"].lower()
        total = int(count) if count.isdigit() else NUMBER_WORDS[count]
        total *= _UNITS[match["unit"][0].lower()]
        if total == 1:
            return Repeat(weekdays=_EVERY_DAY)
        return Repeat(after=total) if 1 < total <= 999 else None
    if match["since"]:
        [start], [end] = _days(match["since"]), _days(match["upto"])
        return Repeat(weekdays=tuple(sorted((start + i) % 7 for i in range((end - start) % 7 + 1))))
    days = _days(match["days"] or match["listed"])
    return Repeat(weekdays=days)


def parse_repeat(text: str, base: date) -> Repeat:
    """O texto inteiro é uma repetição, senão ValueError."""
    clean = " ".join(text.split())
    found = find_repeat(clean, base)
    if found is None or found[1] != (0, len(clean)):
        raise ValueError(
            "Repetição não entendida. Use “toda segunda”, “todo dia 5” ou “a cada 10 dias”."
        )
    return found[0]
