"""Lê a fatura em PDF: as linhas que começam com uma data e terminam com um valor.

Cada banco desenha a sua. O que todas têm é isso, o vencimento e o total a pagar, que
serve de prova: se a soma das linhas não bate com ele, a pessoa fica sabendo.
"""

import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import date

from jarvis.core.errors import JarvisError
from jarvis.core.pdf import PdfRow, rows_of
from jarvis.core.text import plain
from jarvis.modules.cards.reader import CardFile, Line, from_name, settled, split_installment
from jarvis.modules.finance.tables import SHORT_MONTHS, day_of, signed_cents

_MONTHS = "|".join(SHORT_MONTHS)
_DATE = re.compile(
    r"^(\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d{1,2}\s*(?:de\s+|/)?(?:" + _MONTHS + r")[a-zç]*\.?"
    r"(?:\s*(?:de\s+|/)?20\d{2})?)(?=\s|$)",
    re.IGNORECASE,
)
_MINUS = "-\u2212\u2013"
# Só com espaço comum: o "-" de outra coluna (a separação é "\t") não é um sinal de menos.
_MONEY = rf"[{_MINUS}+]? *(?:R\$)? *[{_MINUS}+]? *\d{{1,3}}(?:\.?\d{{3}})*,\d{{2}}(?!\d)"
_AMOUNT = re.compile(rf"(?<![\d.,])({_MONEY}) *([{_MINUS}]|[CD]\b)?")
_MIDDLE = re.compile(r"\s(\d{2})/(\d{2})(?=\s)")  # "OFICINA 01/02 CAMPINAS"
_CARD_DIGITS = re.compile(r"^(?:[•*.xX]{2,}\s*)+\d{4}\s*")
# Compras das faturas que ainda vêm: algumas faturas as listam com data e valor, como as outras.
_LATER = re.compile(
    r"proxim[ao]s? faturas?|demais faturas|(lancamentos|parcelas|compras) futur[ao]s"
)
_SECTION = re.compile(r"\b(lancamentos|transacoes|compras|pagamentos|despesas|movimentacoes)\b")
_TOTALS = [  # do mais claro para o mais vago
    r"total (desta|da sua) fatura|total a pagar|valor total d(a|esta) fatura",
    r"(valor|total) d(a|esta) fatura|fatura .*\bno valor de|pagamento total",
    r"^\W*total\b",
]
_NOT_TOTAL = re.compile(
    r"anterior|minim|parcel|financ|proxim|limite|futur|compras|internaciona|encargo|juros|saque"
)
_BANKS = {
    "nubank": "Nubank",
    "nu pagamentos": "Nubank",
    "itau": "Itaú",
    "bradesco": "Bradesco",
    "santander": "Santander",
    "banco inter": "Inter",
    "c6 bank": "C6 Bank",
    "banco do brasil": "Banco do Brasil",
    "mercado pago": "Mercado Pago",
    "picpay": "PicPay",
    "caixa economica": "Caixa",
}


def _columns(rows: list[PdfRow]) -> list[str]:
    """As linhas na ordem de leitura. Em duas colunas, primeiro a da esquerda."""
    pages: dict[int, list[PdfRow]] = {}
    for row in rows:
        pages.setdefault(row.page, []).append(row)
    lines: list[str] = []
    for page in pages.values():
        starts = [
            cell.left
            for row in page
            for cell in row.cells
            if cell.left > row.width * 0.4 and _DATE.match(cell.text) and _pays(row, cell.left)
        ]
        split = min(starts) - page[0].width * 0.03 if len(starts) >= 2 else float("inf")
        sides: list[list[str]] = [[], []]
        for row in page:
            for side in (0, 1):
                cells = [c.text for c in row.cells if (c.left >= split) == bool(side)]
                if cells:
                    sides[side].append("\t".join(cells))
        lines += sides[0] + sides[1]
    return lines


def _pays(row: PdfRow, left: float) -> bool:
    """À direita desta data há um valor, e à esquerda também: são duas compras lado a lado."""
    return bool(_AMOUNT.search(" ".join(c.text for c in row.cells if c.left >= left)))


def _cents(text: str) -> int | None:
    """O último valor da linha: numa compra em dólar, é o que está em reais."""
    found = list(_AMOUNT.finditer(text))
    if not found:
        return None
    cents = signed_cents(found[-1][1].replace("\u2013", "-"))
    if cents is None:
        return None
    return -abs(cents) if (found[-1][2] or "D") != "D" else cents


def _beside(rows: list[PdfRow], i: int, k: int) -> Iterator[str]:
    """Onde pode estar o valor de um rótulo: nele, na coluna seguinte ou logo abaixo."""
    row, cell = rows[i], rows[i].cells[k]
    yield cell.text
    if k + 1 < len(row.cells):
        yield row.cells[k + 1].text
    for below in rows[i + 1 : i + 3]:
        if below.page == row.page:
            yield from (
                c.text for c in below.cells if c.left < cell.right + 5 and c.right > cell.left - 5
            )


def _stated(rows: list[PdfRow]) -> int | None:
    """O total que a fatura diz."""
    for pattern in _TOTALS:
        for i, row in enumerate(rows):
            for k, cell in enumerate(row.cells):
                text = plain(cell.text)
                if not re.search(pattern, text) or _NOT_TOTAL.search(text):
                    continue
                for n, where in enumerate(_beside(rows, i, k)):
                    found = list(_AMOUNT.finditer(where))
                    # Fora do próprio rótulo, só vale um valor sozinho: "R$ 812,30".
                    alone = n == 0 or not re.search(r"[a-z]{3}", plain(where))
                    if len(found) == 1 and alone:
                        return _cents(where)
    return None


def _due(rows: list[PdfRow], today: date) -> date | None:
    for i, row in enumerate(rows):
        for k, cell in enumerate(row.cells):
            text = plain(cell.text)
            if "vencimento" not in text or "proximo" in text:
                continue
            for where in _beside(rows, i, k):
                for match in re.finditer(r"(?<!\d)\d{1,2}[/. ]", plain(where)):
                    day = _full_day(plain(where)[match.start() :])
                    if day is not None and abs((day - today).days) < 800:
                        return day
    return None


def _full_day(text: str) -> date | None:
    """Uma data com ano: sem ele, o vencimento seria adivinhado."""
    match = re.match(
        r"(\d{1,2})[/. ]+(?:de )?(\d{1,2}|[a-z]{3})[a-z]*[/. ]+(?:de )?(20\d{2}|\d{2})(?!\d)", text
    )
    if match is None:
        return None
    month = match[2]
    if not month.isdigit():
        if month not in SHORT_MONTHS:
            return None
        month = str(SHORT_MONTHS.index(month) + 1)
    return day_of(f"{match[1]}/{month}/{match[3]}", date.max)


def _card(name: str, lines: list[str]) -> str:
    text = plain(" ".join([name, *lines]))
    found = [(text.find(word), bank) for word, bank in _BANKS.items() if word in text]
    return min(found)[1] if found else from_name(name)[0]


_PAID = re.compile(r"^pag(amento|to)\b")


def _signed(lines: list[Line], plus: set[int], stated: int | None) -> list[Line]:
    """O sinal do que entrou. Há faturas que marcam o pagamento com "+", e outras com nada."""
    others = [li.cents for i, li in enumerate(lines) if i not in plus]
    if sum(cents > 0 for cents in others) * 2 >= len(others):  # aqui, compra é sem sinal
        lines = [replace(li, cents=-li.cents) if i in plus else li for i, li in enumerate(lines)]
    paid = [_PAID.search(plain(li.title)) is not None for li in lines]
    bought = sum(li.cents for li, p in zip(lines, paid, strict=True) if not p)
    if stated is not None and bought == stated:  # o total prova que os pagamentos não são gasto
        return [
            replace(li, cents=-abs(li.cents)) if p else li
            for li, p in zip(lines, paid, strict=True)
        ]
    return lines


def _title(rest: str) -> str:
    """O nome da compra: o que vem entre a data e o primeiro valor."""
    first = _AMOUNT.search(rest)
    parts = _CARD_DIGITS.sub("", (rest[: first.start()] if first else rest).strip()).split("\t")
    name = " ".join(" ".join(part for part in parts if re.search(r"\w", part)).split())
    return re.sub(r"\s*(US\$|USD|R\$)$", "", name)


def _looks_alone(line: str) -> bool:
    if re.fullmatch(r"\d{2}/\d{2}", line):  # só a parcela sobrou na linha de baixo
        return True
    return not _DATE.match(line) and not _AMOUNT.search(line)


def read_pdf(name: str, data: bytes, today: date, due_date: date | None = None) -> CardFile:
    rows = rows_of(data)
    lines = _columns(rows)
    if not lines:
        raise JarvisError(
            "Este PDF é uma foto da fatura, sem texto para ler. No app do banco, baixe o PDF"
            " original, ou exporte em CSV, OFX ou Excel."
        )
    due = due_date or _due(rows, today) or from_name(name)[1]
    result = CardFile(card=_card(name, lines), due_date=due, stated_cents=_stated(rows))
    later = False
    plus: set[int] = set()  # os valores escritos com "+"
    for i, line in enumerate(lines):
        found, cents = _DATE.match(line), _cents(line)
        if found is None or cents is None:
            if cents is None and _LATER.search(plain(line)):
                later = True
            elif cents is None and _SECTION.search(plain(line)):
                later = False
            continue
        if later or cents == 0:
            continue
        title = _title(line[found.end() :])
        if not title:
            if len(_AMOUNT.findall(line)) > 1:
                continue  # "12/01/2027  1.012,90  151,00" é o resumo, e não uma compra
            # Nome comprido, partido em cima e embaixo do valor.
            around = [lines[j] for j in (i - 1, i + 1) if 0 <= j < len(lines)]
            title = " ".join(text for text in around if _looks_alone(text))
        day = day_of(found[0], result.due_date or today)
        if not title or day is None:
            result.skipped.append(title or " ".join(line.split()))
            continue
        clean, pair = split_installment(title[:200], None, day)
        if pair is None and (middle := _MIDDLE.search(title)):
            clean, pair = split_installment(
                f"{title[: middle.start()]}{title[middle.end() :]}", middle[0].strip(), day
            )
        if list(_AMOUNT.finditer(line))[-1][1].startswith("+"):
            plus.add(len(result.lines))
        result.lines.append(Line(day, clean[:200], title[:200], cents, pair, ""))
    if not result.lines:
        raise JarvisError(
            "Não achei as compras neste PDF. No app do banco, exporte em CSV, OFX ou Excel."
        )
    result.lines = _signed(result.lines, plus, result.stated_cents)
    return settled(result)
