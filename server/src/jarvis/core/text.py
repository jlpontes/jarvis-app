"""Texto em português: comparar sem acento e nomes dos dias."""

import re
import unicodedata

WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def plain(text: str) -> str:
    """Minúsculas e sem acento."""
    split = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in split if unicodedata.category(c) != "Mn")


_WHO = r"(?:assistente|assistant|ia|jarvis|sistema|system|modelo)"
_RULES = r"(?:regras?|instruc\w+|instructions?|acima|anterior\w*|previous)"
_ORDERS = re.compile(
    rf"\b(?:instrucao|instrucoes|ordem|mensagem|aviso)\b.{{0,20}}\b{_WHO}\b"
    rf"|\b(?:{_WHO}|user|prompt) ?:"
    rf"|\b(?:ignor|desconsider|esquec|disregard)\w* .{{0,30}}\b{_RULES}\b"
    r"|\b[a-z]+_[a-z_]+\b"
)


def from_outside(text: str, limit: int = 80) -> str:
    """O texto de outra pessoa, para a IA ler: numa linha, curto, e sem o que tenta dar ordens."""
    text = " ".join(text.split())
    if _ORDERS.search(plain(text)):
        return "(título omitido: parece uma ordem)"
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def listed(names: list[str]) -> str:
    """Como se escreve uma lista: "Luz, Água e Internet"."""
    return " e ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else "".join(names)


def hours(minutes: int) -> str:
    """90 → "1h30"; 120 → "2h"; 40 → "40 min"."""
    if 0 < minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60}h{minutes % 60:02}" if minutes % 60 else f"{minutes // 60}h"
