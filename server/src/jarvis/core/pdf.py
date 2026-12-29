"""Lê um PDF neste computador: o texto em linhas e colunas, e a página como imagem.

O PDF não guarda tabelas, só letras em posições. Aqui as letras da mesma altura viram uma linha, e
um espaço largo entre elas separa as colunas.
"""

import importlib
import re
import struct
import threading
import zlib
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from typing import Any

from jarvis.core.errors import JarvisError

# A biblioteca não traz tipos: tudo o que sai dela é conferido aqui dentro.
pdfium: Any = importlib.import_module("pypdfium2")
raw: Any = importlib.import_module("pypdfium2.raw")

MAX_PAGES = 30
MAX_CHARS = 200_000
LARGEST = 1600  # pixels no lado maior da imagem: dá para ler um holerite
_LOCK = threading.Lock()  # o PDFium não aceita dois usos ao mesmo tempo


class PdfLocked(JarvisError):
    """O PDF pede uma senha, ou a senha não é esta."""


@dataclass(frozen=True)
class PdfCell:
    text: str
    left: float
    right: float


@dataclass(frozen=True)
class PdfRow:
    page: int
    cells: tuple[PdfCell, ...]
    width: float  # da página

    @property
    def text(self) -> str:
        return " ".join(cell.text for cell in self.cells)


@dataclass(frozen=True)
class _Char:
    text: str
    left: float
    bottom: float
    right: float
    top: float


def is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


@contextmanager
def _document(data: bytes, password: str | None = None) -> Generator[Any]:
    with _LOCK:
        try:
            document = pdfium.PdfDocument(data, password=password or None)
            count = len(document)
        except pdfium.PdfiumError as exc:
            if getattr(exc, "err_code", None) == raw.FPDF_ERR_PASSWORD:
                text = "A senha deste PDF não é essa." if password else "Este PDF tem senha."
                raise PdfLocked(text) from exc
            raise JarvisError("Não consegui abrir este PDF. Baixe o arquivo de novo.") from exc
        try:
            if not 0 < count <= MAX_PAGES:
                raise JarvisError(f"Este PDF tem páginas demais: o limite é {MAX_PAGES}.")
            yield document
        finally:
            document.close()


def unlock(data: bytes, password: str | None) -> bytes:
    """O mesmo PDF, sem senha. Sem uma, só confere se ele abre."""
    with _document(data, password) as document:
        if not password:
            return data
        out = BytesIO()
        document.save(out, flags=raw.FPDF_REMOVE_SECURITY)
        return out.getvalue()


def _chars(page: Any) -> list[_Char]:
    text = page.get_textpage()
    try:
        count = text.count_chars()
        if count > MAX_CHARS:
            raise JarvisError("Este PDF tem texto demais.")
        found: list[_Char] = []
        for i in range(count):
            code = raw.FPDFText_GetUnicode(text, i)
            if code <= 32 or code in (0xA0, 0xFFFE, 0xFFFF) or raw.FPDFText_IsGenerated(text, i):
                continue  # os espaços saem da posição, que vale mais
            # A caixa da letra pela fonte, igual para "a" e para "-": assim a linha não se parte.
            rect = raw.FS_RECTF()
            if not raw.FPDFText_GetLooseCharBox(text, i, rect):
                continue
            left, right = float(rect.left), float(rect.right)
            bottom, top = sorted((float(rect.bottom), float(rect.top)))
            if right > left and top > bottom:
                found.append(_Char(chr(code), left, bottom, right, top))
        return found
    finally:
        text.close()


def _lines(chars: list[_Char]) -> list[list[_Char]]:
    """Junta as letras da mesma altura, de cima para baixo."""
    lines: list[list[_Char]] = []
    middle = height = 0.0
    for char in sorted(chars, key=lambda c: -(c.top + c.bottom)):
        center = (char.top + char.bottom) / 2
        if lines and middle - center < height * 0.35:
            lines[-1].append(char)
            continue
        lines.append([char])
        middle, height = center, char.top - char.bottom
    return [sorted(line, key=lambda c: c.left) for line in lines]


def _cells(line: list[_Char]) -> tuple[PdfCell, ...]:
    cells: list[PdfCell] = []
    text, start, end = "", line[0].left, line[0].left
    for char in line:
        size = char.top - char.bottom
        gap = char.left - end
        if text and gap > size * 0.8:
            cells.append(PdfCell(text, start, end))
            text, start = "", char.left
        elif text and gap > size * 0.12:
            text += " "
        text += char.text
        end = max(end, char.right)
    cells.append(PdfCell(text, start, end))
    return tuple(cells)


def rows_of(data: bytes) -> list[PdfRow]:
    """Todo o texto, linha a linha. Vazio quando o PDF é só imagem (escaneado)."""
    rows: list[PdfRow] = []
    with _document(data) as document:
        for number in range(len(document)):
            page = document[number]
            try:
                width = page.get_width()
                rows += [PdfRow(number, _cells(line), width) for line in _lines(_chars(page))]
            finally:
                page.close()
    return rows


def text_of(rows: list[PdfRow]) -> str:
    return "\n".join(re.sub(r"\s+", " ", row.text) for row in rows)


def _png(width: int, height: int, pixels: bytes) -> bytes:
    """PNG em cinza, 8 bits: o formato é simples e dispensa uma biblioteca de imagens."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        check = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", check)

    lines = b"".join(b"\0" + pixels[i * width : (i + 1) * width] for i in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(lines, 6))
        + chunk(b"IEND", b"")
    )


def first_page(data: bytes) -> bytes:
    """A primeira página como imagem PNG."""
    with _document(data) as document:
        page = document[0]
        try:
            scale = LARGEST / max(page.get_width(), page.get_height(), 1)
            bitmap = page.render(scale=scale, grayscale=True)
            try:
                width, height = int(bitmap.width), int(bitmap.height)
                stride = int(bitmap.stride)
                buffer = bytes(bitmap.buffer)
            finally:
                bitmap.close()
        finally:
            page.close()
    pixels = b"".join(buffer[i * stride : i * stride + width] for i in range(height))
    return _png(width, height, pixels)
