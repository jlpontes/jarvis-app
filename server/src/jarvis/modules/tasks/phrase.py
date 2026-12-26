"""Uma frase vira tarefa: "pagar o boleto sexta às 10h" → título, dia e hora. Por regra, sem IA."""

import re
from datetime import datetime

from jarvis.core.clock import clocks_in
from jarvis.core.dates import days_in
from jarvis.modules.tasks.models import Understood
from jarvis.modules.tasks.repeat import find_repeat

_MARK = "\0"
_LINK = r"até|ate|na|no|em|para|pra|pro|de|às|as|próxim[ao]|proxim[ao]|a\s+partir\s+de"
_HOLE = re.compile(
    rf"(?:(?:\b(?:{_LINK})\s+|[,;]\s*)*{_MARK}(?:\s+que\s+vem\b)?\s*)+", re.IGNORECASE
)
_REMIND = re.compile(
    r"^(?:me\s+)?lembr(?:a|e|ar)(?:-me)?\s+(?:(?:de|do|da|que)\s+)?", re.IGNORECASE
)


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
    clock = next(clocks_in(rest, now, dated=dated), None)
    if clock:
        rest = _cut(rest, clock.span)
    if rest == text:
        return Understood(title=text)
    rest = re.sub(f"{_MARK}+", _MARK, rest)
    title = _REMIND.sub("", _HOLE.sub(" ", rest).strip()).strip(" ,;:-")
    if not title:
        return Understood(title=text)
    due = day.after if day else None
    if due is None and clock and clock.moment:
        due = clock.moment.date()
    return Understood(
        title=title[0].upper() + title[1:],
        due_date=due,
        due_time=clock.options[0] if clock else None,
        repeat=repeat[0].label if repeat else None,
    )
