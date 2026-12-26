"""Datas e horas citadas numa frase, calculadas por regra: modelos locais erram essa conta."""

import re
from datetime import date, datetime, timedelta

from jarvis.assistant.clock import clocks_in

_WEEKDAYS = {
    "segunda": 0,
    "terça": 1,
    "terca": 1,
    "quarta": 2,
    "quinta": 3,
    "sexta": 4,
    "sábado": 5,
    "sabado": 5,
    "domingo": 6,
}
_RELATIVE = {
    "depois de amanhã": 2,
    "depois de amanha": 2,
    "anteontem": -2,
    "ontem": -1,
    "hoje": 0,
    "amanhã": 1,
    "amanha": 1,
}
# A ordem importa: "depois de amanhã" antes de "amanhã".
_PATTERN = re.compile(
    r"\b(?:(?P<relative>" + "|".join(_RELATIVE) + r")"
    r"|(?P<weekday>" + "|".join(_WEEKDAYS) + r")(?:-feira)?"
    r"|(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/(?P<year>\d{4}))?"
    r"|dia (?P<monthday>\d{1,2})(?![\d/]))\b",
    re.IGNORECASE,
)


_PAST = re.compile(
    r"\b(gastei|paguei|comprei|recebi|ganhei|vendi|abasteci|pagaram|depositaram)\b", re.IGNORECASE
)
_FUTURE = re.compile(r"\b(lembr\w+|preciso|tenho|vou|avis\w+|anot\w+)\b", re.IGNORECASE)


def _valid(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _around(candidates: list[date | None], today: date) -> tuple[date | None, date | None]:
    """A primeira data de hoje em diante e a última antes de hoje."""
    known = sorted(c for c in candidates if c is not None)
    after = next((c for c in known if c >= today), None)
    before = next((c for c in reversed(known) if c < today), None)
    return after, before


def _resolve(match: re.Match[str], today: date) -> tuple[date | None, date | None]:
    """(próxima, passada). As duas iguais quando a data não tem dúvida."""
    if relative := match["relative"]:
        exact = today + timedelta(days=_RELATIVE[relative.lower()])
        return exact, exact
    if weekday := match["weekday"]:
        # O mesmo dia da semana de hoje quer dizer 7 dias para frente ou para trás, nunca hoje.
        ahead = (_WEEKDAYS[weekday.lower()] - today.weekday()) % 7 or 7
        behind = (today.weekday() - _WEEKDAYS[weekday.lower()]) % 7 or 7
        return today + timedelta(days=ahead), today - timedelta(days=behind)
    if match["monthday"]:
        day = int(match["monthday"])
        months = [(today.year * 12 + today.month - 1 + i) for i in range(-2, 3)]
        return _around([_valid(m // 12, m % 12 + 1, day) for m in months], today)
    day, month = int(match["day"]), int(match["month"])
    if match["year"]:
        exact = _valid(int(match["year"]), month, day)
        return exact, exact
    return _around([_valid(today.year + i, month, day) for i in (-1, 0, 1)], today)


def date_notes(text: str, now: datetime) -> str:
    """De "me lembra sexta às 3" sai "sexta = 2027-01-01 (a passada foi ...); às 3 = 15:00".

    `now` no fuso da pessoa.
    """
    today = now.date()
    only_past = bool(_PAST.search(text)) and not _FUTURE.search(text)
    notes: dict[str, str] = {}
    for match in _PATTERN.finditer(text):
        after, before = _resolve(match, today)
        word = match[0].lower()
        if after and after == before:
            notes[word] = f"{word} = {after.isoformat()}"
        elif before and only_past and after != today:
            notes[word] = f"{word} = {before.isoformat()}"
        elif after and before:
            notes[word] = f"{word} = {after.isoformat()} (a passada foi {before.isoformat()})"
    dated = any(word != "hoje" for word in notes)
    for clock in clocks_in(text, now, dated=dated):
        day = f"{clock.moment.date().isoformat()} às " if clock.moment else ""
        notes[clock.words] = f"{clock.words} = {day}{clock.options[0]}"
    return "; ".join(notes.values())
