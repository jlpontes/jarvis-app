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
    "cinco": 5,
    "dez": 10,
    "quinze": 15,
    "vinte": 20,
    "trinta": 30,
    "quarenta": 40,
}
_AMOUNT = r"\d{1,3}|" + "|".join(NUMBER_WORDS)
_PERIOD = r"(?:\s+(?:da|de)\s+(?P<{0}>manhã|manha|tarde|noite|madrugada))?"

# A ordem importa: a duração vem antes, para "daqui a 2h" não virar "2 horas da tarde".
_PATTERN = re.compile(
    r"\b(?:"
    r"(?:daqui a|daqui|em)\s+(?:"
    r"(?P<half>meia hora)"
    rf"|(?P<amount>{_AMOUNT})\s*(?P<unit>minutos?|min|horas?|h)\b(?P<and_half>\s+e\s+meia)?"
    r")"
    r"|(?P<noon>meio[- ]dia|meia[- ]noite)(?P<noon_half>\s+e\s+meia)?"
    r"|(?:(?:às|as|até as|até às)\s+)?(?P<hour>\d{1,2})"
    r"(?::(?P<colon>\d{2})|\s?h(?:oras?)?(?P<minute>\d{2})?)(?P<hour_half>\s+e\s+meia)?"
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


def _options(hour: int, minute: int, period: str | None, now: datetime, dated: bool) -> list[str]:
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
        hours = [evening, hour] if hour < 7 else [hour, evening]
        if not dated and f"{hour:02}:{minute:02}" <= f"{now:%H:%M}" < f"{evening:02}:{minute:02}":
            hours = [evening, hour]
    return list(dict.fromkeys(f"{h:02}:{minute:02}" for h in hours))


def clocks_in(text: str, now: datetime, *, dated: bool = False) -> Iterator[Clock]:
    """`now` no fuso da pessoa. `dated`: a frase cita um dia que não é hoje."""
    for match in _PATTERN.finditer(text):
        if match["half"] or match["amount"]:
            yield _duration(match, now)
            continue
        if match["noon"]:
            hour, half, period = 12 if "dia" in match["noon"].lower() else 0, "noon_half", None
        elif match["hour"]:
            words = match[0].lower()
            if "hora" in words and int(match["hour"]) < 13 and not words.startswith(("às", "as")):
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
        found = _options(hour, minute, period.lower() if period else None, now, dated)
        if exact and found and not period:
            found = [f"{hour:02}:{minute:02}"]
        if found:
            yield Clock(match[0].lower(), match.span(), tuple(found))
