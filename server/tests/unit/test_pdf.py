"""PDF: texto em linhas e colunas, senha, o que ele é e a fatura. Tudo inventado."""

import base64
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from jarvis.core import pdf
from jarvis.core.errors import JarvisError
from jarvis.modules.cards.pdf_reader import read_pdf
from jarvis.modules.inbox.kinds import kind_of
from jarvis.modules.inbox.models import DocumentKind
from tests.conftest import Dispatch
from tests.pdfs import Text, make_pdf, table
from tests.unit.test_inbox import folder, put  # noqa: F401  # pyright: ignore[reportUnusedImport]

TODAY = date(2026, 11, 17)
COLUMNS = [40.0, 100.0, 180.0, 480.0]
BILL: list[Text] = [
    (40, 40, "Olá! Sua fatura de dezembro, cartão de crédito"),
    (40, 60, "Data de vencimento: 06 DEZ 2026"),
    *table(80, [40, 480], ["Total a pagar", "R$ 1.234,56"], ["Pagamento mínimo", "R$ 185,00"]),
    (40, 130, "TRANSAÇÕES DE 30 OUT A 30 NOV"),
    *table(
        150,
        COLUMNS,
        ["01 NOV", "•••• 1234", "Mercado Flor", "R$ 234,56"],
        ["05 NOV", "•••• 1234", "Loja Azul - Parcela 2/6", "R$ 500,00"],
        ["10 NOV", "•••• 1234", "Posto Sol", "R$ 550,00"],
        ["12 NOV", "•••• 1234", "Estorno de Loja Verde", "-R$ 50,00"],
        ["06 NOV", "", "Pagamento em 06 NOV", "-R$ 800,00"],
    ),
]


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response.data


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_letters_become_rows_and_columns() -> None:
    rows = pdf.rows_of(make_pdf([(40, 40, "Pão de ló"), (300, 40, "R$ 1,00")], [(40, 40, "fim")]))
    assert [(r.page, [c.text for c in r.cells]) for r in rows] == [
        (0, ["Pão de ló", "R$ 1,00"]),
        (1, ["fim"]),
    ]


def test_first_page_is_a_png() -> None:
    image = pdf.first_page(make_pdf([(40, 40, "x")]))
    assert image.startswith(b"\x89PNG") and int.from_bytes(image[20:24]) == pdf.LARGEST


def test_password() -> None:
    locked = make_pdf([(40, 40, "segredo")], password="12345")
    with pytest.raises(pdf.PdfLocked, match="tem senha"):
        pdf.unlock(locked, None)
    with pytest.raises(pdf.PdfLocked, match="não é essa"):
        pdf.unlock(locked, "99999")
    opened = pdf.unlock(locked, "12345")
    assert pdf.text_of(pdf.rows_of(opened)) == "segredo"  # abre sem pedir de novo


def test_broken_and_huge_files() -> None:
    with pytest.raises(JarvisError, match="Não consegui abrir"):
        pdf.rows_of(b"%PDF-1.7 quebrado")
    with pytest.raises(JarvisError, match="páginas demais"):
        pdf.rows_of(make_pdf(*[[(40.0, 40.0, "x")]] * (pdf.MAX_PAGES + 1)))


def test_bill() -> None:
    read = read_pdf("fatura.pdf", make_pdf(BILL), TODAY)
    assert (read.due_date, read.stated_cents) == (date(2026, 12, 6), 1234_56)
    assert [(li.date.day, li.title, li.cents, li.installment) for li in read.lines] == [
        (1, "Mercado Flor", 234_56, None),
        (5, "Loja Azul", 500_00, (2, 6)),
        (10, "Posto Sol", 550_00, None),
        (12, "Estorno de Loja Verde", -50_00, None),
        (6, "Pagamento em 06 NOV", -800_00, None),
    ]


def test_two_columns_without_the_next_bills() -> None:
    left, right = [40.0, 80.0, 240.0], [320.0, 360.0, 520.0]
    page = [
        *table(40, [40, 240], ["Total desta fatura", "812,30"], ["Fatura anterior", "9,90"]),
        (40, 80, "Vencimento: 10/12/2026"),
        *table(
            120,
            left,
            ["28/10", "PADARIA CENTRAL", "12,30"],
            ["02/11", "FARMACIA VIDA 01/03", "100,00"],
            ["15/11", "MERCADO BOM", "300,00"],
        ),
        *table(120, right, ["16/11", "CINEMA LUZ", "400,00"]),
        (315, 136, "Compras parceladas - próximas faturas"),
        *table(152, right, ["02/11", "FARMACIA VIDA 02/03", "100,00"]),
    ]
    read = read_pdf("fatura.pdf", make_pdf(page), TODAY)
    assert read.stated_cents == sum(li.cents for li in read.lines) == 812_30
    assert [li.installment for li in read.lines] == [None, (1, 3), None, None]


def test_header_over_the_values_and_payment_with_plus() -> None:
    page = [
        *table(
            40,
            [40, 200, 360],
            ["Vencimento", "Total a pagar", "Pagamento mínimo"],
            ["12/12/2026", "R$ 353,00", "R$ 50,00"],
        ),
        *table(
            100,
            [40, 150, 400, 480],
            ["03 de nov. 2026", "PAGAMENTO ON LINE", "-", "+ R$ 640,00"],
            ["11 de nov. 2026", "HOTEL MAR US$ 50,00", "-", "R$ 300,00"],
            ["14 de nov. 2026", "MERCADO 24/7 NORTE", "-", "R$ 53,00"],
        ),
    ]
    read = read_pdf("x.pdf", make_pdf(page), TODAY)
    assert (read.due_date, read.stated_cents) == (date(2026, 12, 12), 353_00)
    assert [(li.title, li.cents) for li in read.lines] == [
        ("PAGAMENTO ON LINE", -640_00),
        ("HOTEL MAR", 300_00),
        ("MERCADO 24/7 NORTE", 53_00),
    ]


def test_minus_after_the_value_and_city_after_the_installment() -> None:
    page = [
        (40, 40, "BRADESCO  Vencimento 15/12/2026"),
        *table(
            80,
            [40, 90, 330, 480],
            ["10/11", "PAGTO. POR DEB EM C/C", "", "500,00-"],
            ["20/10", "OFICINA DO ZE 01/02 CAMPINAS", "", "230,00"],
        ),
    ]
    read = read_pdf("x.pdf", make_pdf(page), TODAY)
    assert read.card == "Bradesco" and read.stated_cents is None
    assert [(li.cents, li.installment) for li in read.lines] == [(-500_00, None), (230_00, (1, 2))]


@pytest.mark.parametrize(
    ("page", "message"),
    [([], "foto da fatura"), ([(40.0, 40.0, "Olá, sua fatura chegou")], "Não achei as compras")],
)
def test_says_why_it_could_not_read(page: list[Text], message: str) -> None:
    with pytest.raises(JarvisError, match=message):
        read_pdf("x.pdf", make_pdf(page), TODAY)


def test_import_uses_the_total_the_bank_charges(dispatch: Dispatch) -> None:
    short = [text for text in BILL if text[2] not in ("Posto Sol",)]  # uma linha que não se lê
    short = [text for text in short if not (text[1] == 182 and text[0] == 40)]
    file = {"name": "fatura.pdf", "content": b64(make_pdf(short))}
    preview = ok(dispatch, "faturas", "ler", **file)
    assert (preview.account, preview.stated_cents, preview.total_cents) == (
        False,
        1234_56,
        684_56,
    )
    saved = ok(dispatch, "faturas", "importar", card="Roxo", due_date="2026-12-06", **file)
    assert (saved.current.total_cents, saved.current.counted_cents) == (1234_56, 684_56)

    # O arquivo completo, de novo: as linhas fecham e não sobra correção nenhuma.
    file["content"] = b64(make_pdf(BILL))
    again = ok(dispatch, "faturas", "importar", card="Roxo", due_date="2026-12-06", **file)
    assert again.current.total_cents == again.current.counted_cents == 1234_56


PAYSLIP: list[Text] = [
    (40, 40, "Recibo de Pagamento de Salário   Folha Mensal   Novembro de 2026"),
    *table(80, COLUMNS, ["Cód.", "Nome", "Vencimentos", "Descontos"], ["1", "Salário", "1,00"]),
    (40, 140, "Valor Líquido 1,00   Salário Base 1,00   F.G.T.S do mês 1,00"),
]
PIX: list[Text] = [
    (40, 40, "Comprovante de Pix"),
    (40, 60, "Valor R$ 85,00"),
    (40, 80, "ID da transação: E000"),
]
ACCOUNT: list[Text] = [(40, 40, "Extrato de conta corrente"), (40, 60, "Saldo anterior 10,00 Pix")]


@pytest.mark.parametrize(
    ("page", "kind"),
    [
        (BILL, DocumentKind.card),
        (PAYSLIP, DocumentKind.payslip),
        (PIX, DocumentKind.receipt),
        (ACCOUNT, DocumentKind.account),
        ([], DocumentKind.scan),
    ],
)
def test_knows_what_it_is(page: list[Text], kind: DocumentKind) -> None:
    assert kind_of(make_pdf(page)) is kind


def test_open_action_asks_for_the_password_only_when_needed(dispatch: Dispatch) -> None:
    locked = b64(make_pdf(BILL, password="12345"))
    asked = ok(dispatch, "entrada", "reconhecer", content=locked)
    assert asked.kind == "locked" and asked.content == ""
    wrong = dispatch("entrada", "reconhecer", content=locked, password="1")
    assert not wrong.ok and wrong.message == "A senha deste PDF não é essa."
    opened = ok(dispatch, "entrada", "reconhecer", content=locked, password="12345")
    assert opened.kind == "card"
    assert base64.b64decode(opened.page).startswith(b"\x89PNG")
    assert dispatch("faturas", "ler", name="f.pdf", content=opened.content).ok
    assert not dispatch("entrada", "reconhecer", content=b64(b"a;b")).ok


def test_a_pdf_in_the_folder_opens_the_right_page(folder: Path, dispatch: Dispatch) -> None:  # noqa: F811
    put(folder, "Holerite nov.pdf", make_pdf(PAYSLIP))
    offers: list[Any] = ok(dispatch, "sugestoes", "listar")
    links = [offer.link for offer in offers if offer.key.startswith("inbox:")]
    assert links == ["/arquivo?entrada=Holerite%20nov.pdf"]
