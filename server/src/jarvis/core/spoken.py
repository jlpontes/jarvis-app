"""Valores ditos em voz alta: "trinta e dois e cinquenta", "212 e 40", "2 livros de 40 cada"."""

import re
from collections.abc import Iterator
from decimal import Decimal

from jarvis.core.text import plain

_UNITS = {
    **{"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6},
    **{"sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13},
    **{"quatorze": 14, "catorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17},
    **{"dezoito": 18, "dezenove": 19},
}
_TENS = {
    **{"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60},
    **{"setenta": 70, "oitenta": 80, "noventa": 90},
}
_HUNDREDS = {
    **{"cem": 100, "cento": 100, "duzentos": 200, "trezentos": 300, "quatrocentos": 400},
    **{"quinhentos": 500, "seiscentos": 600, "setecentos": 700, "oitocentos": 800},
    **{"novecentos": 900},
}
_COINS = {"real", "reais", "conto", "contos", "pila", "pilas"}
_LONELY = {"um", "uma"}  # "um almoço" não é 1 real

# "Deu 212 e 40": só depois de um verbo de dinheiro, senão são dois números quaisquer.
_CENTS = re.compile(
    r"\b(?:deu|gastei|gastamos|paguei|custou|saiu|foi|ficou|torrei|recebi|por|total de)"
    r"(?: r\$)? (?P<all>(?P<whole>\d{1,5}) e (?P<cents>\d{2}))\b(?![,.]\d|/| ?(?:x|h|min|cada)\b)"
)
# "Paguei 40 e 15 de gorjeta" e "30 e 20 no mercado e na padaria" são dois valores.
_TWO_THINGS = re.compile(
    r" (?:de [a-z]|reais|contos?)"
    r"|[^,.;!?]*?(?: e |\b(?:gorjeta|taxa|frete|entrega|servico|multa|juros|troco)\b)"
)
_EACH = re.compile(
    r"\b(?P<count>\d{1,2}|"
    + "|".join(w for w in _UNITS if w not in _LONELY)
    + r") (?:[a-z]+ ){1,3}?(?:de|a|por) (?:r\$ ?)?(?P<price>\d+(?:[.,]\d{1,2})?)"
    r"(?: reais)?,? cada\b"
)


def cents_said(text: str) -> tuple[str, Decimal] | None:
    """ "O mercado deu 212 e 40" → ("212 e 40", 212.40)."""
    said = plain(text)
    match = _CENTS.search(said)
    if match is None or _TWO_THINGS.match(said, match.end()):
        return None
    return match["all"], Decimal(f"{match['whole']}.{match['cents']}")


def _run(words: list[str]) -> tuple[Decimal, int] | None:
    """O número que começa em `words[0]` e quantas palavras ele usa."""
    total = current = at = 0
    room = 1000  # só cabe o que for menor: "trinta e dois" sim, "trinta e cinquenta" não
    while at < len(words):
        word = words[at]
        joined = word == "e" and at > 0
        if joined and at + 1 < len(words):
            word = words[at + 1]
        value = _UNITS.get(word) or _TENS.get(word) or _HUNDREDS.get(word)
        if word == "mil" and not total:
            total, current, room = max(current, 1) * 1000, 0, 1000
        elif value and value < room and (joined or at == 0 or current == 0):
            current += value
            room = 100 if value >= 100 else 10 if value in _TENS.values() else 0
        else:
            break
        at += 2 if joined else 1
    return (Decimal(total + current), at) if at else None


def numbers_said(text: str) -> Iterator[Decimal]:
    """Os números por extenso, com os centavos: "cinco reais e vinte" → 5.20."""
    words = re.findall(r"[a-z]+|\d+|\S", plain(text))
    at = 0
    while at < len(words):
        found = _run(words[at:])
        if found is None:
            at += 1
            continue
        value, used = found
        if words[at] == "mil" and at and words[at - 1].isdigit():  # "3 mil" já foi lido
            at += used
            continue
        alone = used == 1 and words[at] in _LONELY
        at += used
        coins = at < len(words) and words[at] in _COINS
        at += coins
        if alone and not coins:
            continue
        yield value
        if at < len(words) and words[at] == "e":
            rest = words[at + 1 :]
            if rest and rest[0] in ("meio", "meia"):
                yield value + Decimal("0.5")
            elif (cents := _run(rest)) and 0 < cents[0] < 100:
                yield value + cents[0] / 100


def totals_said(text: str) -> Iterator[Decimal]:
    """ "2 livros de 40 cada" → 80."""
    for match in _EACH.finditer(plain(text)):
        count = int(match["count"]) if match["count"].isdigit() else _UNITS[match["count"]]
        yield count * Decimal(match["price"].replace(",", "."))
