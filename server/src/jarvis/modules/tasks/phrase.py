"""Uma frase vira tarefa: "pagar o boleto sexta às 10h" → título, dia e hora. Por regra, sem IA."""

import re
from datetime import datetime, timedelta

from jarvis.core.clock import Clock, clocks_in
from jarvis.core.dates import days_in
from jarvis.modules.tasks.models import Understood
from jarvis.modules.tasks.repeat import find_repeat

_MARK = "\0"
_LINK = (
    r"(?:até|ate|para)(?:\s+[oa])?|na|no|em|pra|pro|de|às|as|à|ao|próxim[ao]|proxim[ao]"
    r"|a\s+partir\s+de"
)
_HOLE = re.compile(
    rf"(?:(?:\b(?:{_LINK})\s+|[,;]\s*)*{_MARK}(?:\s+que\s+vem\b)?\s*)+", re.IGNORECASE
)
_MIDNIGHT = re.compile(r"meia|12")
_REMIND = re.compile(
    r"^(?:me\s+)?lembr(?:a|e|ar)(?:-me)?\s+(?:(?:de|do|da|que)\s+)?", re.IGNORECASE
)

# "Das 9 às 11": a tarefa começa às 9.
_REST = r"(?::\d{2}(?:\s?hs?)?|\s?h(?:oras?|rs?|s)?(?:\d{2})?)?"
_RANGE = re.compile(
    rf"\bdas\s+(?P<start>\d{{1,2}}{_REST})\s+(?:até\s+)?(?:às|as|até)\s+(?P<end>\d{{1,2}}){_REST}"
    r"(?P<period>\s+da\s+(?:manhã|manha|tarde|noite))?(?![\w:/])",
    re.IGNORECASE,
)


def _clock(text: str, now: datetime, dated: bool, said: str) -> Clock | None:
    if found := _RANGE.search(text):
        start = found["start"]
        same_half = int(re.split(r"\D", start)[0]) < int(found["end"])
        first = f"às {start}{(same_half and found['period']) or ''}"
        for clock in clocks_in(first, now, dated=dated, said=said if same_half else first):
            return Clock(found[0], found.span(), clock.options)
    return next(clocks_in(text, now, dated=dated, said=said), None)


def _cut(text: str, span: tuple[int, int]) -> str:
    """Tira o trecho sem mudar as outras posições da frase."""
    return text[: span[0]] + _MARK * (span[1] - span[0]) + text[span[1] :]


def understand(text: str, now: datetime) -> Understood:
    """`now` no fuso da pessoa. Sem dia nem hora na frase, ela volta como veio."""
    text = " ".join(text.replace(_MARK, "").split())
    rest = text
    today = now.date()
    repeat = find_repeat(rest, today)
    if repeat:
        rest = _cut(rest, repeat[1])
    day = next((d for d in days_in(rest, today) if d.after and d.after >= today), None)
    if day:
        rest = _cut(rest, day.span)
    dated = repeat is not None or (day is not None and day.after != today)
    clock = _clock(rest, now, dated, text)
    if clock:
        rest = _cut(rest, clock.span)
    if rest == text:
        return Understood(title=text)
    rest = re.sub(f"{_MARK}+", _MARK, rest)
    title = " ".join(_REMIND.sub("", _HOLE.sub(" ", rest).strip()).split()).strip(" ,;:-")
    if not title:
        return Understood(title=text)
    due = day.after if day else None
    if due is None and clock and clock.moment:
        due = clock.moment.date()
    if due and day and clock and clock.options[0] < "01:00" and _MIDNIGHT.search(clock.words):
        due += timedelta(days=1)  # "hoje à meia-noite" é quando o dia acaba, e a "e meia" também
    return Understood(
        title=title[0].upper() + title[1:],
        due_date=due,
        due_time=clock.options[0] if clock else None,
        repeat=repeat[0].label if repeat else None,
    )
