"""Datas e horas citadas numa frase, calculadas por regra: modelos locais erram essa conta."""

import re
from calendar import monthrange
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from jarvis.core.clock import NUMBER_WORDS, clocks_in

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
MONTHS = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]
_SHORT = [name[:3] for name in MONTHS]  # "3 de fev"
# A ordem importa: "depois de amanhã" antes de "amanhã", "dia 5 de março" antes de "dia 5".
_PATTERN = re.compile(
    r"\b(?:(?P<relative>" + "|".join(_RELATIVE) + r")"
    # "Segunda via", "quinta categoria" e "Sexta-feira Santa" não são o próximo dia da semana.
    r"|(?P<weekday>" + "|".join(_WEEKDAYS) + r")(?!-feira\s+(?:santa|de\s+cinzas)|\s+(?:santa"
    r"|via|parcela|categoria|vez|etapa|fase|parte|edi[çc][ãa]o|temporada|chamada|dose|vers[ãa]o"
    r"|tentativa|op[çc][ãa]o|m[ãa]o)\b)(?:-feira)?"
    r"|(?:dia\s+)?(?P<named>\d{1,2})º?\s+de\s+(?P<name>"
    + "|".join([*MONTHS, "marco", *_SHORT])
    + r")"
    r"(?:\s+de\s+(?P<named_year>\d{4}))?"
    # "3/4 do livro" e "1/2 kg" são pedaços, e não dias.
    r"|(?![1-4]/[2-5]\s+(?:d[aeo]s?|kg|quilos?|litros?|x[íi]caras?|copos?|colher(?:es)?)\b)"
    # A parcela 3 de 12 também não.
    r"(?<!parcela )(?<!presta[çc][ãa]o )(?:dia\s+)?(?P<day>\d{1,2})/(?P<month>\d{1,2})"
    r"(?:/(?P<year>\d{4}|\d{2}))?"
    r"|dia\s+(?P<dashed>\d{1,2}-(?:0[1-9]|1[0-2])(?:-(?:\d{4}|\d{2}))?)(?!-)"
    rf"|daqui\s+a\s+(?P<count>\d{{1,3}}|{'|'.join(NUMBER_WORDS)})"
    r"\s+(?P<unit>dias?|semanas?|m[êe]s(?:es)?)"
    r"|dia (?P<monthday>\d{1,2}|primeiro)º?(?![\d/]))\b",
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


def _ahead(count: str, unit: str, today: date) -> date:
    amount = int(count) if count.isdigit() else NUMBER_WORDS[count]
    if unit != "m":
        return today + timedelta(days=amount * (7 if unit == "s" else 1))
    month = today.year * 12 + today.month - 1 + amount
    year, month = month // 12, month % 12 + 1
    return date(year, month, min(today.day, monthrange(year, month)[1]))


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
        day = 1 if match["monthday"].lower() == "primeiro" else int(match["monthday"])
        months = [(today.year * 12 + today.month - 1 + i) for i in range(-2, 3)]
        return _around([_valid(m // 12, m % 12 + 1, day) for m in months], today)
    if match["count"]:
        exact = _ahead(match["count"].lower(), match["unit"][0].lower(), today)
        return exact, exact
    if match["dashed"]:
        first, second, *rest = match["dashed"].split("-")
        day, month, year = int(first), int(second), rest[0] if rest else None
    elif match["named"]:
        name = match["name"].lower()
        day, month, year = int(match["named"]), _SHORT.index(name[:3]) + 1, match["named_year"]
    else:
        day, month, year = int(match["day"]), int(match["month"]), match["year"]
    if year:
        exact = _valid(int(year) + (2000 if len(year) == 2 else 0), month, day)
        return exact, exact
    return _around([_valid(today.year + i, month, day) for i in range(-4, 5)], today)  # 29/02


@dataclass(frozen=True)
class Day:
    words: str
    span: tuple[int, int]
    after: date | None  # a próxima; igual a `before` quando a data não tem dúvida
    before: date | None


def days_in(text: str, today: date) -> Iterator[Day]:
    """Os dias citados na frase, na ordem."""
    for match in _PATTERN.finditer(text):
        yield Day(match[0].lower(), match.span(), *_resolve(match, today))


def weekdays_in(text: str) -> set[int]:
    """Os dias da semana citados: "segunda e quarta" → {0, 2}; "de segunda a sexta", os cinco."""
    found: set[int] = set()
    last: tuple[int, int] | None = None  # onde o dia anterior acabou, e qual era
    for match in _PATTERN.finditer(text):
        if not (name := match["weekday"]):
            continue
        day = _WEEKDAYS[name.lower()]
        if last and text[last[0] : match.start()].lower().split() in (["a"], ["à"], ["até"]):
            found |= {(last[1] + i) % 7 for i in range((day - last[1]) % 7)}
        found.add(day)
        last = match.end(), day
    return found


_NEXT_WEEK = re.compile(r"\b(semana que vem|pr[óo]xima semana|outra semana)\b", re.IGNORECASE)
_NEXT_MONTH = re.compile(r"\b(m[êe]s que vem|pr[óo]ximo m[êe]s)\b", re.IGNORECASE)


def weeks_in(text: str, today: date) -> dict[str, tuple[date, date]]:
    """Os períodos citados: "semana que vem" é de segunda a domingo."""
    found: dict[str, tuple[date, date]] = {}
    if match := _NEXT_WEEK.search(text):
        monday = today + timedelta(days=7 - today.weekday())
        found[match[0].lower()] = (monday, monday + timedelta(days=6))
    if match := _NEXT_MONTH.search(text):
        first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        last = first.replace(day=monthrange(first.year, first.month)[1])
        found[match[0].lower()] = (first, last)
    return found


def date_notes(text: str, now: datetime) -> str:
    """De "me lembra sexta às 3" sai "sexta = 2027-01-01 (a passada foi ...); às 3 = 15:00".

    `now` no fuso da pessoa.
    """
    today = now.date()
    only_past = bool(_PAST.search(text)) and not _FUTURE.search(text)
    notes: dict[str, str] = {}
    for found in days_in(text, today):
        word, after, before = found.words, found.after, found.before
        if after and after == before:
            notes[word] = f"{word} = {after.isoformat()}"
        elif before and only_past and after != today:
            notes[word] = f"{word} = {before.isoformat()}"
        elif after and before:
            notes[word] = f"{word} = {after.isoformat()} (a passada foi {before.isoformat()})"
    for word, (start, end) in weeks_in(text, today).items():
        notes[word] = f"{word} = {start.isoformat()} a {end.isoformat()}"
    dated = any(word != "hoje" for word in notes)
    for clock in clocks_in(text, now, dated=dated):
        day = f"{clock.moment.date().isoformat()} às " if clock.moment else ""
        notes[clock.words] = f"{clock.words} = {day}{clock.options[0]}"
    return "; ".join(notes.values())
