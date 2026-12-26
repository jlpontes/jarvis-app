"""Lê a fatura exportada pelo banco (CSV ou XLSX) sem depender de qual banco é.

Procura a linha de cabeçalho com data, descrição e valor, onde quer que ela esteja.
"""

import csv
import io
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import openpyxl

from jarvis.core.errors import JarvisError
from jarvis.core.text import plain
from jarvis.modules.finance.money import MAX_CENTS

type Cell = object
type Row = Sequence[Cell]

MAX_ROWS = 5000
MAX_UNZIPPED = 60_000_000  # um xlsx é um zip: um arquivo pequeno pode esconder um enorme

_MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
_ISO = re.compile(r"(20\d{2})[-_.](\d{2})[-_.](\d{2})")
_BRAZILIAN = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2}|\d{2})(?!\d)")
_SHORT = re.compile(r"(\d{1,2})/(\d{1,2})")
_WORDS = re.compile(r"(\d{1,2})\s*(?:de\s+)?([a-z]{3})[a-z]*\.?(?:\s*(?:de\s+)?(\d{4}|\d{2}))?")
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


@dataclass(frozen=True)
class _Columns:
    date: int
    title: int
    amount: int
    installment: int | None
    hint: int | None


def _text(cell: Cell) -> str:
    return "" if cell is None else str(cell).strip()


def _from_csv(data: bytes) -> list[Row]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    if "\0" in text:
        raise JarvisError("Não consegui ler o arquivo. Exporte a fatura em CSV ou Excel (.xlsx).")
    try:
        tables = [list(csv.reader(io.StringIO(text, newline=""), delimiter=d)) for d in ";\t,"]
    except csv.Error as exc:
        raise JarvisError("Este CSV está com o formato quebrado. Exporte de novo.") from exc
    # O separador certo é o que mais parte o arquivo em colunas.
    return list[Row](max(tables, key=lambda rows: sum(len(row) >= 3 for row in rows)))


def _from_xlsx(data: bytes) -> list[Row]:
    broken = JarvisError("Não consegui abrir a planilha. Exporte de novo ou salve como CSV.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            if sum(info.file_size for info in package.infolist()) > MAX_UNZIPPED:
                raise JarvisError("Planilha grande demais para ser uma fatura.")
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except JarvisError:
        raise
    except Exception as exc:
        raise broken from exc
    rows: list[Row] = []
    try:
        for sheet in book.worksheets:
            sheet.reset_dimensions()  # há bancos que gravam o tamanho errado
            for row in sheet.iter_rows(values_only=True):
                rows.append(row)
                if len(rows) > MAX_ROWS:
                    raise JarvisError("Planilha grande demais para ser uma fatura.")
    except JarvisError:
        raise
    except Exception as exc:
        raise broken from exc
    finally:
        book.close()
    return rows


def _rows(data: bytes) -> list[Row]:
    if data.startswith(b"PK"):
        return _from_xlsx(data)
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise JarvisError(
            "Este Excel é do formato antigo (.xls) ou tem senha. Abra e salve como .xlsx ou CSV."
        )
    if data.startswith(b"%PDF"):
        raise JarvisError("PDF ainda não leio. No app do banco, exporte a fatura em CSV ou Excel.")
    rows = _from_csv(data)
    if len(rows) > MAX_ROWS:
        raise JarvisError("Arquivo grande demais para ser uma fatura.")
    return rows


def _columns(row: Row) -> _Columns | None:
    day = title = installment = hint = None
    amounts: list[tuple[int, int]] = []
    names = [plain(_text(cell)) for cell in row]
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
    if any(name.startswith("saldo") for name in names):
        raise JarvisError(
            "Isto parece um extrato de conta, e não uma fatura de cartão. Só leio faturas."
        )
    return _Columns(day, title, min(amounts)[1], installment, hint)


def signed_cents(cell: Cell) -> int | None:
    """Centavos com sinal: "1.214,24", "- 2.008,90", "R$ -5", "(12,50)", 12.5. Senão, None."""
    if isinstance(cell, bool) or cell is None:
        return None
    if isinstance(cell, int | float | Decimal):
        text, negative = str(cell), cell < 0
    else:
        text = _text(cell)
        negative = "-" in text or "\u2212" in text or text.startswith("(")
        text = re.sub(r"r\$|brl|[\s\u00a0()+\-\u2212]", "", text, flags=re.IGNORECASE)
        if "," in text and "." in text:  # o último separador é o dos centavos
            thousands = "." if text.rfind(",") > text.rfind(".") else ","
            text = text.replace(thousands, "")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
            text = text.replace(".", "")
        text = text.replace(",", ".")
    try:
        cents = int((abs(Decimal(text)) * 100).quantize(Decimal(1)))
    except InvalidOperation, ValueError, OverflowError:
        return None
    if cents > MAX_CENTS:
        return None
    return -cents if negative else cents


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year + 2000 if year < 100 else year, month, day)
    except ValueError:
        return None


def _day(cell: Cell, until: date) -> date | None:
    """A data da linha. Sem ano, é a última vez que esse dia passou antes de `until`."""
    if isinstance(cell, datetime):
        return cell.date()
    if isinstance(cell, date):
        return cell
    text = plain(_text(cell))
    if match := _ISO.match(text):
        return _make(int(match[1]), int(match[2]), int(match[3]))
    if match := _BRAZILIAN.match(text):
        return _make(int(match[3]), int(match[2]), int(match[1]))
    if match := _SHORT.fullmatch(text):
        day, month = int(match[1]), int(match[2])
    elif (match := _WORDS.match(text)) and match[2] in _MONTHS:
        day, month = int(match[1]), _MONTHS.index(match[2]) + 1
        if match[3]:
            return _make(int(match[3]), month, day)
    else:
        return None
    found = _make(until.year, month, day)
    return found if found is None or found <= until else _make(until.year - 1, month, day)


def _split_installment(title: str, cell: Cell, day: date) -> tuple[str, tuple[int, int] | None]:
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
    if pair is None and (from_cell := _INSTALLMENT_CELL.search(_text(cell))):
        pair = valid(from_cell[1], from_cell[2])
    return title, pair


def _from_name(name: str) -> tuple[str, date | None]:
    """ "Nubank_2027-01-06.csv" → ("Nubank", 06/01/2027)."""
    stem = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    due = None
    if match := _ISO.search(stem):
        due = _make(int(match[1]), int(match[2]), int(match[3]))
    elif match := _BRAZILIAN.search(stem.replace("_", "-")):
        due = _make(int(match[3]), int(match[2]), int(match[1]))
    words = [
        word
        for word in re.findall(r"[^\W\d_]+", stem)
        if plain(word) not in {"fatura", "faturas", "cartao", "de", "do", "extrato", "export"}
        and plain(word)[:3] not in _MONTHS
    ]
    return " ".join(words[:3])[:40] or "Cartão", due


def _due_in(row: Row) -> date | None:
    """ "Vencimento: 10/01/2027" nas linhas antes da tabela, junto ou em células vizinhas."""
    if "vencimento" not in plain(" ".join(_text(cell) for cell in row)):
        return None
    for cell in row:
        if isinstance(cell, datetime):
            return cell.date()
        if match := _BRAZILIAN.search(_text(cell)):
            return _make(int(match[3]), int(match[2]), int(match[1]))
    return None


_MONEY_BACK = re.compile(r"\b(pag(amento|to)|estorno|reembolso|devolucao|credito de)\b")


def read_statement(name: str, data: bytes, today: date, due_date: date | None = None) -> CardFile:
    rows = _rows(data)
    card, due = _from_name(name)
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
        title = " ".join(_text(cells.get(columns.title)).split())[:200]
        cents = signed_cents(cells.get(columns.amount))
        if not title or cents is None or cents == 0:
            continue  # linha vazia, subtítulo ou "0,00"
        # Uma compra pode ser do dia do vencimento, mas não de depois.
        day = _day(cells.get(columns.date), result.due_date or today)
        if day is None:
            result.skipped.append(title)
            continue
        extra = cells.get(columns.installment) if columns.installment is not None else None
        clean, pair = _split_installment(title, extra, day)
        hint = _text(cells.get(columns.hint)) if columns.hint is not None else ""
        result.lines.append(Line(day, clean, title, cents, pair, hint))
    if columns is None:
        raise JarvisError(
            "Não achei a tabela da fatura. Ela precisa ter as colunas data, descrição e valor."
        )
    if not result.lines:
        raise JarvisError("A tabela está aí, mas sem nenhuma compra.")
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
