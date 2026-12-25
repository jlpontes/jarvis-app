"""Dinheiro: entra como texto ou número em reais, vira centavos inteiros. Nunca `float`."""

import re
from decimal import Decimal, InvalidOperation

MAX_CENTS = 100_000_000_000  # R$ 1 bilhão: acima disso é erro de digitação

_THOUSANDS_ONLY = re.compile(r"^\d{1,3}(\.\d{3})+$")  # "1.234" em português é mil e pouco
_BRAZILIAN = re.compile(r"^(\d+|\d{1,3}(\.\d{3})+),\d{1,2}$")  # "1.234,56"
_PLAIN = re.compile(r"^\d+(\.\d{1,2})?$")  # "1234.56"


def parse_amount(value: object) -> Decimal:
    """Aceita 32.5, "32,50", "R$ 1.234,56" e "1.234" (mil duzentos e trinta e quatro)."""
    error = ValueError(f"Valor inválido: '{value}'. Use algo como 32,50.")
    if isinstance(value, bool) or not isinstance(value, int | float | str | Decimal):
        raise error
    text = str(value).strip().removeprefix("R$").strip()
    if isinstance(value, str) and (_THOUSANDS_ONLY.match(text) or _BRAZILIAN.match(text)):
        text = text.replace(".", "").replace(",", ".")
    elif isinstance(value, float | Decimal):
        # 32.0 e 32.50 passam; 32.555 não: ninguém paga meio centavo.
        text = format(Decimal(text).normalize(), "f")
    if not _PLAIN.match(text):
        raise error
    try:
        amount = Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise error from exc
    if amount <= 0:
        raise ValueError("O valor precisa ser maior que zero.")
    if amount * 100 > MAX_CENTS:
        raise ValueError("Valor alto demais. Confira se não sobrou algum zero.")
    return amount


def to_cents(amount: Decimal) -> int:
    return int(amount * 100)


def format_brl(cents: int) -> str:
    """123456 → "R$ 1.234,56"."""
    sign = "-" if cents < 0 else ""
    reais, rest = divmod(abs(cents), 100)
    return f"{sign}R$ {reais:,}".replace(",", ".") + f",{rest:02d}"
