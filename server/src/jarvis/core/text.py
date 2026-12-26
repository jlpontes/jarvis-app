"""Texto em português: comparar sem acento e nomes dos dias."""

import unicodedata

WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def plain(text: str) -> str:
    """Minúsculas e sem acento."""
    split = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in split if unicodedata.category(c) != "Mn")
