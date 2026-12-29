"""Lê as tabelas que os bancos exportam (CSV, XLSX e OFX) e entende os valores e as datas delas."""

import csv
import html
import io
import re
import zipfile
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import openpyxl

from jarvis.core.errors import JarvisError
from jarvis.core.text import plain
from jarvis.modules.finance.money import MAX_CENTS

type Cell = object
type Row = Sequence[Cell]

MAX_ROWS = 5000
MAX_UNZIPPED = 60_000_000  # um xlsx é um zip: um arquivo pequeno pode esconder um enorme

SHORT_MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
_COMPACT = re.compile(r"(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])")  # "20261220"
ISO = re.compile(r"(20\d{2})[-_.](\d{2})[-_.](\d{2})")
BRAZILIAN = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2}|\d{2})(?!\d)")
_SHORT = re.compile(r"(\d{1,2})/(\d{1,2})")
_WORDS = re.compile(r"(\d{1,2})\s*(?:de\s+)?([a-z]{3})[a-z]*\.?(?:\s*(?:de\s+)?(\d{4}|\d{2}))?")


def text_of(cell: Cell) -> str:
    return "" if cell is None else str(cell).strip()


def _decoded(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _from_csv(data: bytes) -> list[Row]:
    text = _decoded(data)
    if "\0" in text:
        raise JarvisError("Não consegui ler o arquivo. Exporte em CSV, OFX ou Excel (.xlsx).")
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
                raise JarvisError("Planilha grande demais.")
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
                    raise JarvisError("Planilha grande demais.")
    except JarvisError:
        raise
    except Exception as exc:
        raise broken from exc
    finally:
        book.close()
    return rows


def read_rows(data: bytes) -> list[Row]:
    if data.startswith(b"PK"):
        return _from_xlsx(data)
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise JarvisError(
            "Este Excel é do formato antigo (.xls) ou tem senha. Abra e salve como .xlsx ou CSV."
        )
    if b"<OFX>" in data[:4000].upper():
        rows = _from_ofx(data)
        if len(rows) > MAX_ROWS:
            raise JarvisError("Arquivo grande demais.")
        return rows
    if data.startswith(b"%PDF"):
        raise JarvisError(
            "Extrato em PDF ainda não leio. No app do banco, exporte em CSV, OFX ou Excel."
        )
    rows = _from_csv(data)
    if len(rows) > MAX_ROWS:
        raise JarvisError("Arquivo grande demais.")
    return rows


_OFX_ITEM = re.compile(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>|$)", re.S | re.I)


def _ofx_field(block: str, tag: str) -> str:
    """No OFX antigo a marca não fecha: o valor vai até a próxima, ou até o fim da linha."""
    found = re.search(rf"<{tag}>([^<\r\n]*)", block, re.IGNORECASE)
    return html.unescape(found[1]).strip() if found else ""


def is_ofx_card(data: bytes) -> bool:
    text = data.upper()
    return b"<CREDITCARDMSGSRSV1>" in text and b"<BANKMSGSRSV1>" not in text


def _from_ofx(data: bytes) -> list[Row]:
    """As mesmas colunas de um CSV. Só o extrato de conta leva o identificador."""
    text = _decoded(data)
    card = is_ofx_card(data)
    rows: list[Row] = [["Data", "Descrição", "Valor", *([] if card else ["Identificador"])]]
    for block in _OFX_ITEM.findall(text):
        day = re.sub(r"^(\d{4})(\d{2})(\d{2}).*", r"\1-\2-\3", _ofx_field(block, "DTPOSTED"))
        parts = [_ofx_field(block, "NAME"), _ofx_field(block, "MEMO")]
        title = " - ".join(dict.fromkeys(filter(None, parts)))
        value = _ofx_field(block, "TRNAMT")
        if card:
            rows.append([day, title, value])
            continue
        if _ofx_field(block, "TRNTYPE").upper() == "DEBIT" and value[:1].isdigit():
            value = f"-{value}"  # há bancos que só dizem no tipo que o dinheiro saiu
        rows.append([day, title, value, _ofx_field(block, "FITID")])
    return rows


def signed_cents(cell: Cell) -> int | None:
    """Centavos com sinal: "1.214,24", "- 2.008,90", "R$ -5", "(12,50)", 12.5. Senão, None."""
    if isinstance(cell, bool) or cell is None:
        return None
    if isinstance(cell, int | float | Decimal):
        text, negative = str(cell), cell < 0
    else:
        text = text_of(cell)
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


def make_day(year: int, month: int, day: int) -> date | None:
    try:
        return date(year + 2000 if year < 100 else year, month, day)
    except ValueError:
        return None


def day_of(cell: Cell, until: date) -> date | None:
    """A data da linha. Sem ano, é a última vez que esse dia passou antes de `until`."""
    if isinstance(cell, datetime):
        return cell.date()
    if isinstance(cell, date):
        return cell
    text = plain(text_of(cell))
    if match := ISO.match(text):
        return make_day(int(match[1]), int(match[2]), int(match[3]))
    if match := _COMPACT.fullmatch(text):
        return make_day(int(match[1]), int(match[2]), int(match[3]))
    if match := BRAZILIAN.match(text):
        return make_day(int(match[3]), int(match[2]), int(match[1]))
    if match := _SHORT.fullmatch(text):
        day, month = int(match[1]), int(match[2])
    elif (match := _WORDS.match(text)) and match[2] in SHORT_MONTHS:
        day, month = int(match[1]), SHORT_MONTHS.index(match[2]) + 1
        if match[3]:
            return make_day(int(match[3]), month, day)
    else:
        return None
    found = make_day(until.year, month, day)
    return found if found is None or found <= until else make_day(until.year - 1, month, day)
