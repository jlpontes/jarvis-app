"""Lê a fatura exportada pelo banco (CSV, XLSX ou OFX) sem depender de qual banco é.

Procura a linha de cabeçalho com data, descrição e valor, onde quer que ela esteja.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from jarvis.core.errors import JarvisError
from jarvis.core.text import plain
from jarvis.modules.finance.tables import (
    BRAZILIAN,
    ISO,
    SHORT_MONTHS,
    Cell,
    Row,
    day_of,
    make_day,
    read_rows,
    signed_cents,
    text_of,
)

_INSTALLMENT = re.compile(
    r"[\s\-(]*\b(?:parcela|parc\.?)\s*(\d{1,2})\s*(?:/|de)\s*(\d{1,2})\)?", re.IGNORECASE
)
_INSTALLMENT_END = re.compile(r"[\s\-(]+(\d{1,2})/(\d{1,2})\)?\s*$")
_INSTALLMENT_CELL = re.compile(r"(\d{1,2})\s*(?:/|de)\s*(\d{1,2})")


@dataclass(frozen=True)
class Line:
    date: date
    title: str  # sem a parte da parcela
    raw_title: str
    cents: int
    installment: tuple[int, int] | None
    hint: str  # a categoria que o banco deu, se deu


@dataclass
class CardFile:
    card: str
    due_date: date | None
    lines: list[Line] = field(default_factory=list[Line])
    skipped: list[str] = field(default_factory=list[str])
    stated_cents: int | None = None  # o total que a própria fatura diz; só o PDF traz


@dataclass(frozen=True)
class _Columns:
    date: int
    title: int
    amount: int
    installment: int | None
    hint: int | None


def _columns(row: Row) -> _Columns | None:
    day = title = installment = hint = None
    amounts: list[tuple[int, int]] = []
    names = [plain(text_of(cell)) for cell in row]
    for i, name in enumerate(names):
        if len(name) > 40:
            return None  # cabeçalho é curto: isto é um texto solto
        if day is None and (name.startswith("data") or name == "date"):
            day = i
        elif name.startswith(("valor", "amount", "montante", "quantia", "value")):
            if re.search(r"us\$|usd|dolar|original", name):
                continue
            better = "r$" in name or "brl" in name or "parcela" in name
            amounts.append((0 if better else 2 if "total" in name else 1, i))
        elif installment is None and name.startswith(("parcela", "installment")):
            installment = i
        elif hint is None and name.startswith(("categoria", "category")):
            hint = i
        elif title is None and re.match(
            r"descri|estabelecimento|tit(le|ulo)|lancamento|historico|loja|detalhe|movimenta", name
        ):
            title = i
    if day is None or title is None or not amounts:
        return None
    return _Columns(day, title, min(amounts)[1], installment, hint)


def split_installment(title: str, cell: Cell, day: date) -> tuple[str, tuple[int, int] | None]:
    """Separa "Loja - Parcela 2/6" em ("Loja", (2, 6))."""

    def valid(number: str, total: str) -> tuple[int, int] | None:
        pair = int(number), int(total)
        return pair if 1 <= pair[0] <= pair[1] and pair[1] >= 2 else None

    # `title` "x 08/12" pode ser a data da compra repetida, e não a parcela 8 de 12.
    at_end = _INSTALLMENT_END.search(title)
    if at_end and (int(at_end[1]), int(at_end[2])) == (day.day, day.month):
        at_end = None
    match = _INSTALLMENT.search(title) or at_end
    pair = valid(match[1], match[2]) if match else None
    if match and pair:
        title = f"{title[: match.start()]} {title[match.end() :]}".strip(" -") or title
    if pair is None and (from_cell := _INSTALLMENT_CELL.search(text_of(cell))):
        pair = valid(from_cell[1], from_cell[2])
    return title, pair


def from_name(name: str) -> tuple[str, date | None]:
    """ "Nubank_2027-01-06.csv" → ("Nubank", 06/01/2027)."""
    stem = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    due = None
    if match := ISO.search(stem):
        due = make_day(int(match[1]), int(match[2]), int(match[3]))
    elif match := BRAZILIAN.search(stem.replace("_", "-")):
        due = make_day(int(match[3]), int(match[2]), int(match[1]))
    words = [
        word
        for word in re.findall(r"[^\W\d_]+", stem)
        if plain(word) not in {"fatura", "faturas", "cartao", "de", "do", "extrato", "export"}
        and plain(word)[:3] not in SHORT_MONTHS
    ]
    return " ".join(words[:3])[:40] or "Cartão", due


def _due_in(row: Row) -> date | None:
    """ "Vencimento: 10/01/2027" nas linhas antes da tabela, junto ou em células vizinhas."""
    if "vencimento" not in plain(" ".join(text_of(cell) for cell in row)):
        return None
    for cell in row:
        if isinstance(cell, datetime):
            return cell.date()
        if match := BRAZILIAN.search(text_of(cell)):
            return make_day(int(match[3]), int(match[2]), int(match[1]))
    return None


_MONEY_BACK = re.compile(r"\b(pag(amento|to)|estorno|reembolso|devolucao|credito de)\b")


def read_statement(name: str, data: bytes, today: date, due_date: date | None = None) -> CardFile:
    rows = read_rows(data)
    card, due = from_name(name)
    result = CardFile(card=card, due_date=due_date or due)
    columns: _Columns | None = None
    for row in rows:
        if found := _columns(row):
            columns = found
            continue
        if columns is None:
            result.due_date = result.due_date or _due_in(row)
            continue
        cells = dict(enumerate(row))
        title = " ".join(text_of(cells.get(columns.title)).split())[:200]
        cents = signed_cents(cells.get(columns.amount))
        if not title or cents is None or cents == 0:
            continue  # linha vazia, subtítulo ou "0,00"
        # Uma compra pode ser do dia do vencimento, mas não de depois.
        day = day_of(cells.get(columns.date), result.due_date or today)
        if day is None:
            result.skipped.append(title)
            continue
        extra = cells.get(columns.installment) if columns.installment is not None else None
        clean, pair = split_installment(title, extra, day)
        hint = text_of(cells.get(columns.hint)) if columns.hint is not None else ""
        result.lines.append(Line(day, clean, title, cents, pair, hint))
    if columns is None:
        raise JarvisError(
            "Não achei a tabela da fatura. Ela precisa ter as colunas data, descrição e valor."
        )
    if not result.lines:
        raise JarvisError("A tabela está aí, mas sem nenhuma compra.")
    return settled(result)


def settled(result: CardFile) -> CardFile:
    """Acerta o sinal e as datas das parcelas, qualquer que seja o formato do arquivo."""
    # Pagamento e estorno já vêm com o sinal contrário: não dizem nada sobre as compras.
    bought = [li for li in result.lines if not _MONEY_BACK.search(plain(li.raw_title))]
    if sum(line.cents < 0 for line in bought) * 2 > len(bought):
        # Há bancos que mostram a compra como negativa.
        result.lines = [replace(li, cents=-li.cents) for li in result.lines]
    result.lines = _in_cycle(result.lines)
    return result


def _in_cycle(lines: list[Line]) -> list[Line]:
    """Há bancos que repetem a data da compra em toda parcela. A 5ª não é gasto de 4 meses atrás:
    ela conta a partir do primeiro dia da fatura."""
    fresh = [li.date for li in lines if li.installment is None or li.installment[0] == 1]
    if not fresh:
        return lines
    start = max(min(fresh), max(fresh) - timedelta(days=45))
    return [
        replace(li, date=start)
        if li.installment and li.installment[0] > 1 and li.date < start - timedelta(days=15)
        else li
        for li in lines
    ]
