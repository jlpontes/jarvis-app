"""Lê o extrato da conta sem depender de qual banco é: procura o cabeçalho e entende as colunas."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from jarvis.core.errors import JarvisError
from jarvis.core.pdf import is_pdf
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

_TITLE = re.compile(
    r"descri|estabelecimento|titulo|lancamento|historico|detalhe|memo|favorecido|transaction_type"
)
_ID = re.compile(r"identificador|fitid|id da transacao|reference_id")
_IN, _OUT = re.compile(r"credito|entradas?\b"), re.compile(r"debito|saidas?\b")
_SIGN = re.compile(
    r"deb(ito)?s?\s*[_/]\s*cred|cred(ito)?s?\s*[_/]\s*deb|entradas?\s*/\s*saida|deb_?cred"
    r"|d/c|c/d|natureza|tipo|inf\.?$"
)
_MINUS, _PLUS = {"d", "debito", "saida", "deb"}, {"c", "credito", "entrada", "cred"}
_AFTER = re.compile(r"\s*([CD])$", re.IGNORECASE)  # "1.500,00 D"
_BALANCE = re.compile(r"^(saldo|sdo)\b|^s a l d o|\bsaldo (anterior|do dia|final|total)\b")
_DAILY = re.compile(r"^s a l d o|\bsaldo do dia\b")
_MOVES = re.compile(
    r"\bpix\W+(enviado|recebido|transf|qrs|qr code|des|rem)|\btransferencia (enviada|recebida)"
    r"|\b(ted|boleto|deposito|salario|proventos|int pag|sispag|saque|compra no debito)\b"
)
OFTEN = 0.3  # a parte das linhas que fala em Pix, boleto... num extrato sem outras pistas
_BANKS = {"nu": "Nubank", "nubank": "Nubank", "itau": "Itaú", "inter": "Inter"}
_WORDS_OUT = {"extrato", "conta", "corrente", "lancamentos", "de", "da", "do", "a", "ate", "export"}
_FILE_WORDS = {"ofx", "csv", "xlsx", "copia", "meu", "minha", "statement", "account", "banco"}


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
    unnamed: tuple[int, ...]  # sem título: num banco, é onde fica o "C" ou "D"
    sure: bool  # só um extrato de conta tem colunas assim


def _columns(row: Row) -> _Columns | None:
    names = [plain(text_of(cell)) for cell in row]
    if any(len(name) > 40 for name in names):
        return None
    found: dict[str, int] = {}
    titles: list[int] = []
    balance = False
    for i, name in enumerate(names):
        if name.startswith("data") or name == "date" or name.endswith("_date"):
            found.setdefault("day", i)
        elif name.startswith("saldo") or name.endswith("_balance"):
            balance = True
        elif _ID.match(name):
            found.setdefault("id", i)
        elif name.startswith(("valor", "amount", "quantia", "montante")) or (
            name.endswith("_amount")
        ):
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
        unnamed=tuple(i for i, name in enumerate(names) if not name),
        sure=balance or both or "id" in found,
    )


def is_account(data: bytes) -> bool:
    """É o extrato da conta, e não a fatura do cartão?"""
    if is_ofx_card(data) or is_pdf(data):
        return False
    columns: _Columns | None = None
    titles: list[str] = []
    for row in read_rows(data):
        if found := _columns(row):
            columns = found
            if found.sure:
                return True
        elif columns is not None:
            title = plain(_title(row, columns))
            if _DAILY.search(title):
                return True  # fatura não tem saldo do dia
            if title and not _BALANCE.search(title):
                titles.append(title)
    moves = sum(bool(_MOVES.search(title)) for title in titles)
    # Uma linha só não decide: "Pagamento de boleto" também aparece em fatura.
    return moves >= max(len(titles) * OFTEN, min(2, len(titles)), 1)


def _cell(row: Row, index: int | None) -> object:
    return row[index] if index is not None and index < len(row) else None


def _title(row: Row, columns: _Columns) -> str:
    """Há bancos que dizem o tipo numa coluna e com quem foi na outra."""
    parts = [" ".join(text_of(_cell(row, i)).split()) for i in columns.titles]
    return " - ".join(dict.fromkeys(filter(None, parts)))[:300]


def _value(cell: object) -> tuple[int | None, str]:
    """(centavos, "c" ou "d" se estava escrito junto): "1.500,00 D"."""
    if isinstance(cell, str) and (after := _AFTER.search(cell.strip())):
        return signed_cents(cell.strip()[: after.start()]), after[1].lower()
    return signed_cents(cell), ""


def _cents(row: Row, columns: _Columns) -> int | None:
    if columns.amount is None:
        came, went = (_value(_cell(row, i))[0] for i in (columns.credit, columns.debit))
        return abs(came) if came else -abs(went) if went else came if went is None else went
    cents, letter = _value(_cell(row, columns.amount))
    beside = (columns.sign,) if columns.sign is not None else columns.unnamed
    for index in beside:
        said = plain(text_of(_cell(row, index)))
        letter = letter or (said if said in _MINUS | _PLUS else "")
    if cents and letter in _MINUS:
        return -abs(cents)
    return abs(cents) if cents and letter in _PLUS else cents


def _account_name(name: str) -> str:
    stem = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    words = [
        word
        for word in re.findall(r"[^\W\d_]+", stem)
        if plain(word) not in _WORDS_OUT | _FILE_WORDS and plain(word)[:3] not in SHORT_MONTHS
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
        if not title or cents == 0 or _BALANCE.search(plain(title)):
            continue
        if cents is None:
            if day_of(_cell(row, columns.day), today) is not None:  # não é rodapé
                result.skipped.append(title)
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
