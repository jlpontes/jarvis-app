"""Lê o extrato da conta sem depender de qual banco é: procura o cabeçalho e entende as colunas."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from jarvis.core.errors import JarvisError
from jarvis.core.text import plain
from jarvis.modules.finance.tables import (
    SHORT_MONTHS,
    Row,
    day_of,
    is_ofx_card,
    read_rows,
    signed_cents,
    text_of,
)

_TITLE = re.compile(r"descri|estabelecimento|titulo|lancamento|historico|detalhe|memo|favorecido")
_ID = re.compile(r"identificador|fitid|id da transacao")
_IN, _OUT = re.compile(r"credito|entradas?\b"), re.compile(r"debito|saidas?\b")
_SIGN = re.compile(r"deb_?/?cred|d/c|c/d|natureza|tipo")
_MINUS, _PLUS = {"d", "debito", "saida", "deb"}, {"c", "credito", "entrada", "cred"}
_AFTER = re.compile(r"\s*([CD])$", re.IGNORECASE)  # "1.500,00 D"
_BALANCE = re.compile(r"^(saldo|sdo)\b|^s a l d o|\bsaldo (anterior|do dia|final|total)\b")
_MOVES = re.compile(
    r"\b(pix (enviado|recebido)|transferencia (enviada|recebida)|ted|boleto|deposito|salario)\b"
)
OFTEN = 0.3  # a parte das linhas que fala em Pix, boleto... num extrato sem outras pistas
_BANKS = {"nu": "Nubank", "nubank": "Nubank", "itau": "Itaú", "inter": "Inter"}
_WORDS_OUT = {"extrato", "conta", "corrente", "lancamentos", "de", "da", "do", "a", "export", "ofx"}


@dataclass(frozen=True)
class AccountRow:
    date: date
    title: str
    cents: int
    bank_id: str | None


@dataclass
class AccountFile:
    account: str
    rows: list[AccountRow] = field(default_factory=list[AccountRow])
    skipped: list[str] = field(default_factory=list[str])


@dataclass(frozen=True)
class _Columns:
    day: int
    titles: tuple[int, ...]
    amount: int | None
    credit: int | None
    debit: int | None
    sign: int | None
    bank_id: int | None
    sure: bool  # só um extrato de conta tem colunas assim


def _columns(row: Row) -> _Columns | None:
    names = [plain(text_of(cell)) for cell in row]
    if any(len(name) > 40 for name in names):
        return None
    found: dict[str, int] = {}
    titles: list[int] = []
    balance = False
    for i, name in enumerate(names):
        if name.startswith("data") or name == "date":
            found.setdefault("day", i)
        elif name.startswith("saldo"):
            balance = True
        elif _ID.match(name):
            found.setdefault("id", i)
        elif name.startswith(("valor", "amount", "quantia", "montante")):
            found.setdefault("amount", i)
        elif _SIGN.match(name):
            found.setdefault("sign", i)
        elif _IN.match(name):
            found.setdefault("credit", i)
        elif _OUT.match(name):
            found.setdefault("debit", i)
        elif _TITLE.match(name):
            titles.append(i)
    both = "credit" in found and "debit" in found
    if "day" not in found or not titles or not (both or "amount" in found):
        return None
    return _Columns(
        day=found["day"],
        titles=tuple(titles),
        amount=None if both else found["amount"],
        credit=found.get("credit") if both else None,
        debit=found.get("debit") if both else None,
        sign=found.get("sign"),
        bank_id=found.get("id"),
        sure=balance or both or "id" in found,
    )


def is_account(data: bytes) -> bool:
    """É o extrato da conta, e não a fatura do cartão?"""
    if is_ofx_card(data):
        return False
    columns: _Columns | None = None
    titles: list[str] = []
    for row in read_rows(data):
        if found := _columns(row):
            columns = found
            if found.sure:
                return True
        elif columns is not None:
            titles.append(plain(_title(row, columns)))
    return bool(titles) and sum(map(bool, map(_MOVES.search, titles))) >= len(titles) * OFTEN


def _cell(row: Row, index: int | None) -> object:
    return row[index] if index is not None and index < len(row) else None


def _title(row: Row, columns: _Columns) -> str:
    """Há bancos que dizem o tipo numa coluna e com quem foi na outra."""
    parts = [" ".join(text_of(_cell(row, i)).split()) for i in columns.titles]
    return " - ".join(dict.fromkeys(filter(None, parts)))[:300]


def _cents(row: Row, columns: _Columns) -> int | None:
    if columns.amount is None:
        came, went = (signed_cents(_cell(row, i)) for i in (columns.credit, columns.debit))
        return abs(came) if came else -abs(went) if went else None
    cell = _cell(row, columns.amount)
    text = text_of(cell)
    letter = plain(text_of(_cell(row, columns.sign)))
    if isinstance(cell, str) and (after := _AFTER.search(text)):
        cell, letter = text[: after.start()], after[1].lower()
    cents = signed_cents(cell)
    if cents and letter in _MINUS:
        return -abs(cents)
    return abs(cents) if cents and letter in _PLUS else cents


def _account_name(name: str) -> str:
    stem = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    words = [
        word
        for word in re.findall(r"[^\W\d_]+", stem)
        if plain(word) not in _WORDS_OUT and plain(word)[:3] not in SHORT_MONTHS
    ]
    bank = next((_BANKS[plain(w)] for w in words if plain(w) in _BANKS), None)
    return bank or " ".join(words[:2])[:40] or "Conta"


def read_account(name: str, data: bytes, today: date) -> AccountFile:
    result = AccountFile(account=_account_name(name))
    columns: _Columns | None = None
    for row in read_rows(data):
        if found := _columns(row):
            columns = found
            continue
        if columns is None:
            continue
        title, cents = _title(row, columns), _cents(row, columns)
        if not title or not cents or _BALANCE.search(plain(title)):
            continue
        day = day_of(_cell(row, columns.day), today)
        if day is None or day > today:  # agendado: ainda não aconteceu
            result.skipped.append(title)
            continue
        bank_id = text_of(_cell(row, columns.bank_id)) or None
        result.rows.append(AccountRow(day, title, cents, bank_id))
    if columns is None:
        raise JarvisError(
            "Não achei a tabela do extrato. Ela precisa ter as colunas data, descrição e valor."
        )
    if not result.rows:
        raise JarvisError("A tabela está aí, mas sem nenhum lançamento.")
    return result


def keys_of(rows: Sequence[AccountRow]) -> list[str]:
    """O que diz que linha é. Dois cafés iguais no mesmo dia são o 1º e o 2º. O identificador do
    banco não serve sozinho: há bancos que o repetem, ou mudam a cada arquivo."""
    count: dict[str, int] = {}
    keys: list[str] = []
    for row in rows:
        base = f"{row.date}|{plain(row.title)}|{row.cents}"
        count[base] = count.get(base, 0) + 1
        keys.append(f"{base}|{count[base]}")
    return keys
