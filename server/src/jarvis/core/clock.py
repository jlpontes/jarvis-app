"""Horas citadas numa frase, calculadas por regra: "às 3", "8 da noite", "daqui a 20 minutos"."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta

NUMBER_WORDS = {
    "um": 1,
    "uma": 1,
    "dois": 2,
    "duas": 2,
    "três": 3,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
    "onze": 11,
    "doze": 12,
    "quinze": 15,
    "vinte": 20,
    "trinta": 30,
    "quarenta": 40,
    "cinquenta": 50,
}
_AMOUNT = r"\d{1,3}|" + "|".join(NUMBER_WORDS)
_PERIOD = r"(?:\s+(?:da|de)\s+(?P<{0}>manhã|manha|tarde|noite|madrugada))?"

# O dia da frase: "toda manhã às 8", "acordar às 6", "hoje à noite, às 9".
_EARLY = re.compile(r"\b(manhã|manha|manhãs|manhas|acordar|levantar|despertar|v[oô]o)\b", re.I)
_LATE = re.compile(r"\b(tarde|tardes|noite|noites)\b", re.I)
# "2 h de estacionamento" é duração; "15h de sexta" é hora.
_OF_SOMETHING = re.compile(
    r"\s+de\s+(?!hoje|amanh|segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo|\d)\w", re.I
)

# A ordem importa: a duração vem antes, para "daqui a 2h" não virar "2 horas da tarde".
_PATTERN = re.compile(
    r"\b(?:"
    # "De 8 em 8 horas" é um intervalo.
    r"(?:daqui a|daqui|(?<!\d )em)\s+(?:"
    r"(?P<half>meia hora)"
    rf"|(?P<amount>{_AMOUNT})\s*(?P<unit>minutos?|min|horas?|h)\b(?P<and_half>\s+e\s+meia)?"
    r")"
    r"|(?P<noon>meio[- ]dia|meia[- ]noite)(?P<noon_half>\s+e\s+meia)?"
    r"|(?:(?:às|as|até as|até às)\s+)?(?P<hour>\d{1,2})"
    # "10:30h", "14hs" e "10h30min" também são horas.
    r"(?::(?P<colon>\d{2})(?:\s?h(?:rs?|s)?)?"
    r"|\s?h(?:oras?|rs?|s)?(?:(?P<minute>\d{2})(?:\s?min(?:utos)?)?)?)(?P<hour_half>\s+e\s+meia)?"
    + _PERIOD.format("period")
    # "as 3" sem crase só vale se a frase acaba ali: "apaga as 3 tarefas" não é hora.
    + r"|(?:às|as(?=\s+\d{1,2}\s*(?:$|[,.;!?]|e meia|d[ae] |hoje|amanh)))"
    + r"\s+(?P<bare>\d{1,2})(?P<bare_half>\s+e\s+meia)?"
    + _PERIOD.format("bare_period")
    + r"|(?P<spoken>\d{1,2})\s+da\s+(?P<spoken_period>manhã|manha|tarde|noite|madrugada)"
    r")(?![\w:/])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Clock:
    words: str
    span: tuple[int, int]  # onde está na frase
    options: tuple[str, ...]  # "HH:MM"; a primeira é a mais provável
    moment: datetime | None = None  # só nas durações: o instante exato


def _duration(match: re.Match[str], now: datetime) -> Clock:
    if match["half"]:
        delta = timedelta(minutes=30)
    else:
        text = match["amount"].lower()
        amount = int(text) if text.isdigit() else NUMBER_WORDS[text]
        hours = match["unit"].lower().startswith("h")
        delta = timedelta(hours=amount) if hours else timedelta(minutes=amount)
        if match["and_half"]:
            delta += timedelta(minutes=30) if hours else timedelta(seconds=30)
    moment = now + delta
    return Clock(match[0].lower(), match.span(), (f"{moment:%H:%M}",), moment)


_SPAN = re.compile(
    r"\bd[ae]s?\s+(?P<h1>\d{1,2})(?:[h:](?P<m1>\d{2})?)?\s*(?:h(?:oras?|rs?|s)?)?"
    r"\s+(?:às|as|a|até|ate)(?:\s+(?:às|as))?\s+(?P<h2>\d{1,2})(?:[h:](?P<m2>\d{2})?)?(?![\d/%,.]\d)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Span:
    options: tuple[str, ...]  # as horas possíveis: "das 7 às 9" serve de manhã e à noite
    minutes: int


def spans_in(text: str) -> Iterator[Span]:
    """ "Aula das 19 às 22" → 19:00, 22:00 e 180 minutos."""
    for match in _SPAN.finditer(text):
        first = int(match["h1"]) * 60 + int(match["m1"] or 0)
        last = int(match["h2"]) * 60 + int(match["m2"] or 0)
        if last <= first and last < 12 * 60:  # "das 11 às 2"
            last += 12 * 60
        if not first < last < 24 * 60:
            continue
        later = [m + 12 * 60 for m in (first, last)] if last < 12 * 60 else []
        clocks = [f"{m // 60:02}:{m % 60:02}" for m in (first, last, *later)]
        yield Span(tuple(clocks), last - first)


def _hint(text: str) -> str | None:
    early, late = _EARLY.search(text), _LATE.search(text)
    return None if bool(early) == bool(late) else "manhã" if early else "tarde"


def _options(
    hour: int, minute: int, period: str | None, now: datetime, dated: bool, written: bool
) -> list[str]:
    """As leituras possíveis de uma hora, da mais provável para a menos."""
    if hour > 23 or minute > 59:
        return []
    if period in ("tarde", "noite"):
        hours = [0 if hour == 12 and period == "noite" else hour + 12 if hour < 12 else hour]
    elif period or hour > 12 or hour == 0:
        hours = [hour]
    else:
        evening = hour + 12 if hour < 12 else hour
        # "às 3" é 15h e "às 9" é 9h. Sem dia citado, vale a próxima vez que o relógio marcar isso.
        # Escrita como "6h" ou "5h50", costuma ser cedo mesmo.
        hours = [evening, hour] if hour < (5 if written else 7) else [hour, evening]
        if not dated and f"{hour:02}:{minute:02}" <= f"{now:%H:%M}" < f"{evening:02}:{minute:02}":
            hours = [evening, hour]
    return list(dict.fromkeys(f"{h:02}:{minute:02}" for h in hours))


def clocks_in(
    text: str, now: datetime, *, dated: bool = False, said: str | None = None
) -> Iterator[Clock]:
    """`now` no fuso da pessoa. `dated`: a frase cita um dia que não é hoje. `said`: a frase
    inteira, se `text` for só uma parte."""
    hint = _hint(said or text)
    for match in _PATTERN.finditer(text):
        if match["half"] or match["amount"]:
            yield _duration(match, now)
            continue
        if match["noon"]:
            hour, half, period = 12 if "dia" in match["noon"].lower() else 0, "noon_half", None
        elif match["hour"]:
            words = match[0].lower()
            length = "hora" in words or _OF_SOMETHING.match(text, match.end())
            marked = words.startswith(("às", "as", "até")) or match["period"] or match["colon"]
            if length and int(match["hour"]) < 13 and not marked:
                continue  # "2 horas de reunião" é duração
            hour, half, period = int(match["hour"]), "hour_half", match["period"]
        elif match["bare"]:
            hour, half, period = int(match["bare"]), "bare_half", match["bare_period"]
        else:
            hour, half, period = int(match["spoken"]), None, match["spoken_period"]
        minute = int(match["colon"] or match["minute"] or 0)
        if half and match[half]:
            minute = 30
        # "15:00" e "09:00" já dizem tudo; "9:00" não.
        exact = bool(match["colon"]) and len(match["hour"]) == 2
        period = period.lower() if period else None if match["noon"] else hint
        found = _options(hour, minute, period, now, dated, bool(match["hour"]))
        if exact and found and not period:
            found = [f"{hour:02}:{minute:02}"]
        if found:
            yield Clock(match[0].lower(), match.span(), tuple(found))
