"""O extrato da conta: formatos de vários bancos, com pessoas e lojas inventadas."""

import base64
import io
from datetime import UTC, date, datetime
from typing import Any

import openpyxl
import pytest

from jarvis.modules.accounts.reader import is_account, read_account
from jarvis.modules.accounts.sorting import describe, kind_of
from tests.conftest import Dispatch

NOW = datetime(2026, 12, 26, 14, tzinfo=UTC)

NUBANK = """Data,Valor,Identificador,Descrição
01/12/2026,6200.00,6750a1b2-0001-4c4c-9d9d-000000000001,Transferência recebida pelo Pix - EMPRESA MODELO LTDA - 12.345.678/0001-00 - BANCO X (0001) Agência: 1 Conta: 1-1
02/12/2026,-80.00,6750a1b2-0001-4c4c-9d9d-000000000002,Transferência enviada pelo Pix - MARIA DA SILVA - •••.123.456-•• - NU PAGAMENTOS - IP (0260) Agência: 1 Conta: 2-2
03/12/2026,-12.50,6750a1b2-0001-4c4c-9d9d-000000000003,Compra no débito - PADARIA MODELO
03/12/2026,-12.50,6750a1b2-0001-4c4c-9d9d-000000000004,Compra no débito - PADARIA MODELO
05/12/2026,-1500.00,6750a1b2-0001-4c4c-9d9d-000000000005,Pagamento de boleto efetuado - IMOBILIARIA SOL
06/12/2026,-900.00,6750a1b2-0001-4c4c-9d9d-000000000006,Pagamento de fatura
07/12/2026,-500.00,6750a1b2-0001-4c4c-9d9d-000000000007,Aplicação RDB
"""  # noqa: E501

OFX = """OFXHEADER:100
DATA:OFXSGML
CHARSET:1252

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261201100000[-3:BRT]
<TRNAMT>6200.00
<FITID>001
<MEMO>PAGTO SALARIO
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261202100000[-3:BRT]
<TRNAMT>-45.90
<FITID>001
<MEMO>PIX QRS PADARIA SOL 02/12
</STMTTRN>
<STMTTRN>
<TRNTYPE>OTHER
<DTPOSTED>11300200
<TRNAMT>10.00
<FITID>
<MEMO>Saldo Anterior
</STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, *, now: datetime = NOW, **args: Any) -> Any:
        response = dispatch(module, action, now=now, **args)
        assert response.ok, response.message
        return response

    return run


def sent(text: str | bytes, name: str = "extrato.csv") -> dict[str, str]:
    data = text.encode() if isinstance(text, str) else text
    return {"name": name, "content": base64.b64encode(data).decode()}


def rows(text: str | bytes, name: str = "extrato.csv") -> list[tuple[str, int]]:
    data = text.encode() if isinstance(text, str) else text
    assert is_account(data)
    return [(r.title, r.cents) for r in read_account(name, data, NOW.date()).rows]


# Os formatos


def test_text_before_the_table_and_two_title_columns() -> None:
    inter = (
        "Extrato Conta Corrente\nConta ;123\nPeríodo ;01/12/2026 a 26/12/2026\n\n"
        "Data Lançamento;Histórico;Descrição;Valor;Saldo\n"
        "02/12/2026;Pix enviado;Maria da Silva;-1.080,00;500,00\n"
        "03/12/2026;Pix recebido;Bia;20,00;520,00\n"
    )
    assert rows(inter) == [
        ("Pix enviado - Maria da Silva", -108000),
        ("Pix recebido - Bia", 2000),
    ]


def test_money_in_and_out_in_separate_columns() -> None:
    c6 = (
        "Data Lançamento,Data Contábil,Título,Descrição,Entrada(R$),Saída(R$),Saldo do Dia(R$)\n"
        "02/12/2026,02/12/2026,Pix enviado para Bia,Pix enviado,0.00,80.00,20.00\n"
        "03/12/2026,03/12/2026,Recebimento salario,Empresa,6200.00,0.00,6220.00\n"
    )
    assert [cents for _, cents in rows(c6)] == [-8000, 620000]


def test_the_letter_says_the_sign() -> None:
    caixa = (
        '"Conta";"Data_Mov";"Nr_Doc";"Historico";"Valor";"Deb_Cred"\n'
        '"1";"20/12/2026";"9";"PIX ENVIADO BIA";"80,00";"D"\n'
        '"1";"21/12/2026";"9";"CRED SALARIO";"900,00";"C"\n'
    )
    assert rows(caixa) == [("PIX ENVIADO BIA", -8000), ("CRED SALARIO", 90000)]
    assert rows("Data;Histórico;Valor;Saldo\n02/12/2026;Luz;80,00 D;1\n") == [("Luz", -8000)]


def test_a_spreadsheet_and_the_balance_lines() -> None:
    book = openpyxl.Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Data", "Histórico", "Docto.", "Crédito (R$)", "Débito (R$)", "Saldo (R$)"])
    sheet.append([datetime(2026, 12, 1), "SALDO ANTERIOR", None, None, None, 100])
    sheet.append([datetime(2026, 12, 2), "CONTA DE LUZ", 1, None, 150.5, -50.5])
    sheet.append([datetime(2026, 12, 30), "AGENDADO", 1, None, 10, 0])
    out = io.BytesIO()
    book.save(out)
    assert rows(out.getvalue(), "extrato.xlsx") == [("CONTA DE LUZ", -15050)]


def test_ofx_with_a_repeated_id_and_a_broken_date() -> None:
    assert rows(OFX, "extrato.ofx") == [
        ("PAGTO SALARIO", 620000),
        ("PIX QRS PADARIA SOL 02/12", -4590),
    ]


def test_a_card_statement_is_not_an_account() -> None:
    card = b"date,title,amount\n2026-12-01,Padaria,12.00\n2026-12-02,Pix no Credito,50.00\n"
    assert not is_account(card)
    in_ofx = OFX.replace("BANKMSGSRSV1", "CREDITCARDMSGSRSV1").encode()
    assert not is_account(in_ofx)


# O que cada linha é


@pytest.mark.parametrize(
    ("title", "cents", "text"),
    [
        ("Transferência enviada pelo Pix - MARIA DA SILVA - •••.1", -1, "Pix para Maria da Silva"),
        ("Transferência Recebida - Bia Souza - •••.1", 1, "Transferência de Bia Souza"),
        ("PIX TRANSF JOAO S12/12", -1, "Pix para Joao S12/12"),
        ("PIX QRS PADARIA SOL 02/12", -1, "Pix para Padaria Sol"),
        ("Pix enviado para Bia - Pix enviado", -1, "Pix para Bia"),
        ("Pix recebido de Bia Souza", 1, "Pix de Bia Souza"),
        ('Pix enviado: "Cp :123456-Bia Souza"', -1, "Pix para Bia Souza"),
        ("Compra no débito - PADARIA MODELO", -1, "Padaria Modelo"),
        ("Compra no débito via NuPay - LOJA AZUL", -1, "Loja Azul"),
        ("Pagamento de boleto efetuado - IMOBILIARIA SOL", -1, "Imobiliaria Sol"),
        ('Compra no debito: "No estabelecimento MERCADO BOM"', -1, "Mercado Bom"),
        ("Estorno - Compra no débito - LOJA AZUL", 1, "Estorno: Loja Azul"),
        ("Reembolso recebido pelo Pix - BIA SOUZA - •••.1", 1, "Estorno: Bia Souza"),
        ("Pix - Enviado - 02/12 10:11 MARIA DA SILVA", -1, "Pix para Maria da Silva"),
        ("Pix - Recebido - 02/12 10:11 BIA SOUZA", 1, "Pix de Bia Souza"),
        ("CONTA DE LUZ", -1, "Conta de Luz"),
    ],
)  # fmt: skip
def test_names_people_recognize(title: str, cents: int, text: str) -> None:
    assert describe(title, cents) == text


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("Pagamento de fatura", "card"),
        ("PAGTO FATURA CARTAO", "card"),
        ("Aplicação RDB", "saved"),
        ("Resgate CDB", "saved"),
        ("Rendimento pago conta", "counts"),
        ("TED mesma titularidade", "own"),
        ("Pagamento de boleto efetuado - IMOBILIARIA", "counts"),
        ("Transferência enviada pelo Pix - Resende", "counts"),
        ("PGTO FAT CARTAO C6", "card"),
        ("GASTOS CARTAO DE CREDITO", "card"),
        ("Pagto cartão crédito", "card"),
        ("PAGTO ITAUCARD", "card"),
        ("Pagamento de fatura - NU PAGAMENTOS SA", "card"),
        ("DEB AUTOM FATURA VIVO", "counts"),
        ("PAGAMENTO FATURA ENEL", "counts"),
        ("PAG FATURA CLARO", "counts"),
        ("Pagamento de fatura Banco do Brasil", "card"),
        ("Pagamento de fatura - Banco Santander (Brasil) S.A.", "card"),
        ("Pagamento fatura Porto Seguro", "card"),
        ("Pagamento fatura Renner", "card"),
        ("SEGURO CARTAO DE CREDITO", "counts"),
        ("ANUIDADE CARTAO DE CREDITO", "counts"),
        ("Estorno pagamento de fatura", "counts"),
    ],
)
def test_what_does_not_count(title: str, kind: str) -> None:
    assert kind_of(title) == kind


# Trazer


def month(ok: Any) -> list[tuple[str, int, str]]:
    items = ok("financas", "listar", month="2026-12").data
    return sorted((t.description, t.amount_cents, t.kind) for t in items)


def test_only_what_counts_enters_and_once(ok: Any) -> None:
    file = sent(NUBANK, "NU_123_01DEZ2026_26DEZ2026.csv")
    preview = ok("extrato", "ler", **file).data
    assert (preview.account, preview.first_day) == ("Nubank", date(2026, 12, 1))
    assert "5 lançamentos novos" in ok("extrato", "importar", account="Nubank", **file).message
    assert month(ok) == [
        ("Imobiliaria Sol", 150000, "expense"),
        ("Padaria Modelo", 1250, "expense"),
        ("Padaria Modelo", 1250, "expense"),
        ("Pix de Empresa Modelo Ltda", 620000, "income"),
        ("Pix para Maria da Silva", 8000, "expense"),
    ]
    assert "Nada de novo" in ok("extrato", "importar", account="nubank", **file).message

    more = sent(
        NUBANK + "08/12/2026,-30.00,6750a1b2-0001-4c4c-9d9d-000000000008,Compra no débito - LOJA\n"
    )
    states = [li.state for li in ok("extrato", "ler", **more).data.lines]
    assert states == ["imported"] * 7 + ["new"]
    (one, *_) = ok("extrato", "importar", account="Nubank", **more).data
    assert (one.count, one.expense_cents) == (1, 3000)


def test_what_was_already_told_is_recognized(ok: Any) -> None:
    ok("financas", "add", description="Presente da Maria", amount=80, date="2026-12-01")
    ok("financas", "add", description="Pão, dinheiro", amount=12.5, date="2026-12-03")
    ok("planejamento", "nova_conta", name="Imobiliária Sol", amount=1450, day=5)
    ok(
        "planejamento",
        "pagar_conta",
        bill="Imobiliária Sol",
        now=datetime(2026, 12, 5, 12, tzinfo=UTC),
    )
    lines = ok("extrato", "ler", **sent(NUBANK)).data.lines
    known = {li.description: li.known_as for li in lines if li.state == "known"}
    assert known == {
        "Pix para Maria da Silva": "Presente da Maria",
        "Imobiliaria Sol": "Imobiliária Sol",
    }
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    ok("extrato", "remover", id=1)  # o que a pessoa lançou fica
    assert [d for d, _, _ in month(ok)] == ["Imobiliária Sol", "Presente da Maria", "Pão, dinheiro"]


def test_the_choice_is_remembered(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", flip=[1, 5], **sent(NUBANK))
    names = [d for d, _, _ in month(ok)]
    assert "Pix para Maria da Silva" not in names and "Pagamento de fatura" in names
    january = NUBANK.replace("/12/2026", "/01/2027").replace("0001-4c4c", "0002-4c4c")
    lines = ok("extrato", "ler", now=datetime(2027, 1, 20, tzinfo=UTC), **sent(january)).data.lines
    assert [li.kind for li in lines][:2] == ["counts", "own"]
    assert lines[5].kind == "counts"


def test_a_deleted_entry_does_not_come_back(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    for item in ok("financas", "listar", month="2026-12").data:
        ok("financas", "remover", id=item.id)
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    assert month(ok) == []


def test_card_and_account_do_not_take_each_others_entries(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    card = sent("date,title,amount\n2026-12-03,Padaria Modelo,12.50\n", "Nubank_2027-01-06.csv")
    assert ok("faturas", "ler", **card).data.repeated == []
    ok("faturas", "importar", card="Nubank", due_date="2027-01-06", **card)
    assert len(month(ok)) == 6


def test_the_card_screen_recognizes_an_account_statement(ok: Any, dispatch: Dispatch) -> None:
    assert ok("faturas", "ler", **sent(NUBANK)).data.account
    refused = dispatch("faturas", "importar", card="X", due_date="2027-01-06", **sent(NUBANK))
    assert not refused.ok and "extrato da conta" in refused.message


def test_salary_and_yield_have_their_category(ok: Any) -> None:
    text = OFX.replace("PIX QRS PADARIA SOL 02/12", "RENDIMENTO PAGO CONTA").replace(
        "-45.90", "45.90"
    )
    text = text.replace("DEBIT", "CREDIT")
    lines = ok("extrato", "ler", **sent(text, "extrato.ofx")).data.lines
    assert [li.category for li in lines] == ["salário", "rendimentos"]


def test_after_a_month_asks_for_the_next_one(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))

    def offered(now: datetime) -> list[str]:
        offers = ok("sugestoes", "listar", now=now).data
        return [o.title for o in offers if o.link == "/extrato"]

    assert offered(datetime(2027, 1, 10, 14, tzinfo=UTC)) == []
    assert offered(datetime(2027, 1, 12, 14, tzinfo=UTC)) == ["Trazer o extrato Nubank de novo?"]
    assert offered(datetime(2027, 6, 1, 14, tzinfo=UTC)) == []


def test_a_statement_pays_the_bill_of_the_month(ok: Any) -> None:
    start = datetime(2026, 12, 1, 14, tzinfo=UTC)
    ok("planejamento", "nova_conta", name="Aluguel", amount=1500, day=5, now=start)
    text = NUBANK.replace("IMOBILIARIA SOL", "ALUGUEL SOL")
    ok("extrato", "importar", account="Nubank", **sent(text))
    (bill,) = ok("planejamento", "panorama", month="2026-12").data.bills
    assert bill.paid_cents == 150000


# O que a revisão achou


def balance(ok: Any, month: str = "2026-12") -> tuple[int, int]:
    data = ok("financas", "resumo", month=month).data
    return data.income_cents, data.expense_cents


def test_the_same_file_under_another_name_does_not_double(ok: Any) -> None:
    ok("extrato", "importar", account="Conta", **sent(NUBANK))
    before = balance(ok)
    ok(
        "extrato",
        "importar",
        account="Outra",
        **sent("Data;Histórico;Valor;Saldo\n20/12/2026;X;-1;1"),
    )
    for name in ("Conta", "Cópia", "Outra"):
        assert "Nada de novo" in ok("extrato", "importar", account=name, **sent(NUBANK)).message
    assert balance(ok) == (before[0], before[1] + 100)


def test_another_format_of_the_same_days_does_not_double(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    rows = [line.split(",") for line in NUBANK.splitlines()[1:]]
    items = [
        f"<STMTTRN><DTPOSTED>{d[6:]}{d[3:5]}{d[:2]}<TRNAMT>{v}<FITID>{i}<MEMO>outro texto {i}"
        for i, (d, v, *_) in enumerate([*rows, ("08/12/2026", "-9.00")])
    ]
    ofx = f"<OFX><BANKMSGSRSV1>{''.join(items)}</BANKMSGSRSV1></OFX>"
    lines = ok("extrato", "ler", **sent(ofx, "Nubank.ofx")).data.lines
    assert [li.state for li in lines] == ["imported"] * 7 + ["new"]


def test_two_accounts_on_the_same_days_are_both_kept(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    other = (
        "Data;Histórico;Valor;Saldo\n03/12/2026;Café;-12,50;1\n04/12/2026;Luz;-90,00;1\n"
        "05/12/2026;Gás;-30,00;1\n"
    )
    lines = ok("extrato", "ler", **sent(other)).data.lines
    assert [li.state for li in lines] == ["new"] * 3


BB = """Data;Lançamento;Detalhes;N° documento;Valor
30/11/2026;Saldo Anterior;;;100,00
01/12/2026;Recebimento de Proventos;;1;6.200,00
02/12/2026;Pix - Enviado;02/12 10:11 MARIA DA SILVA;2;-80,00
31/12/2026;S A L D O;;;6.220,00
"""


def test_a_statement_without_balance_or_id_columns() -> None:
    assert rows(BB) == [
        ("Recebimento de Proventos", 620000),
        ("Pix - Enviado - 02/12 10:11 MARIA DA SILVA", -8000),
    ]
    itau = "Data;Lançamento;Valor\n01/12/2026;PIX TRANSF BIA01/12;-80,00\n"
    itau += "02/12/2026;INT PAG TIT 109;-90,00\n" + ";;\n" * 10
    assert is_account(itau.encode())
    card = "Data;Descrição;Valor\n01/12/2026;Padaria;12,00\n02/12/2026;Cinema;30,00\n"
    card += "02/12/2026;Pagamento de boleto - Loja Azul;50,00\n"
    assert not is_account(card.encode())


@pytest.mark.parametrize("header", ["Débito/Crédito", "Crédito/Débito", "Inf.", "", "D/C"])
def test_every_way_to_say_debit(header: str) -> None:
    text = f"Data;Histórico;Valor;{header};Saldo\n02/12/2026;Luz;80,00;D;1\n02/12/2026;X;9,00;C;1\n"
    assert rows(text) == [("Luz", -8000), ("X", 900)]


def test_ofx_that_only_says_debit_in_the_type() -> None:
    assert rows(OFX.replace("-45.90", "45.90"), "x.ofx")[1][1] == -4590


def test_dates_without_separators_and_unreadable_values() -> None:
    text = "Data;Histórico;Crédito;Débito;Saldo\n20261220;Luz;;80,00 D;1\n20261221;Gás;;??;1\n"
    read = read_account("x.csv", text.encode(), NOW.date())
    assert [(r.date.day, r.cents) for r in read.rows] == [(20, -8000)]
    assert read.skipped == ["Gás"]


def test_a_choice_on_a_nameless_pix_is_not_learned(ok: Any) -> None:
    text = "Data;Histórico;Valor;Saldo\n02/{m};PIX ENVIADO;-80,00;1\n03/{m};PIX ENVIADO;-9,00;1\n"
    ok("extrato", "importar", account="B", flip=[0], **sent(text.replace("{m}", "11/2026")))
    lines = ok("extrato", "ler", **sent(text.replace("{m}", "12/2026"))).data.lines
    assert [li.kind for li in lines] == ["counts", "counts"]


def test_a_refund_with_the_same_bank_id_still_counts(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    back = NUBANK.splitlines()[0] + "\n09/12/2026,80.00,6750a1b2-0001-4c4c-9d9d-000000000002,"
    lines = ok("extrato", "ler", **sent(back + "Reembolso recebido pelo Pix - MARIA")).data.lines
    assert [li.state for li in lines] == ["new"]


def test_the_entry_goes_to_the_line_with_its_name(ok: Any) -> None:
    ok("financas", "add", description="Padaria Modelo", amount=12.5, date="2026-12-03")
    text = (
        "Data;Histórico;Valor;Saldo\n01/12/2026;Pix enviado - Bia Souza;-12,50;1\n"
        "03/12/2026;Compra no débito - PADARIA MODELO;-12,50;1\n"
    )
    lines = ok("extrato", "ler", **sent(text)).data.lines
    assert [li.known_as for li in lines] == [None, "Padaria Modelo"]
    # E a pessoa pode dizer que não é o mesmo.
    ok("extrato", "importar", account="B", apart=[1], **sent(text))
    assert len(month(ok)) == 3


def test_a_bus_card_is_not_a_credit_card(ok: Any) -> None:
    ok("financas", "add", description="Recarga do cartão de ônibus", amount=50, date="2026-12-02")
    text = "Data;Histórico;Valor;Saldo\n02/12/2026;PIX ENVIADO TRANSPORTES;-50,00;1\n"
    assert ok("extrato", "ler", **sent(text)).data.lines[0].state == "known"


def test_the_person_can_say_it_is_a_card(ok: Any) -> None:
    text = "Data;Descrição;Valor\n01/12/2026;Pix parcelado;12,00\n02/12/2026;Boleto Loja;30,00\n"
    text += "03/12/2026;Boleto Sol;5,00\n"
    assert ok("faturas", "ler", **sent(text)).data.account
    assert len(ok("faturas", "ler", is_card=True, **sent(text)).data.items) == 3
    ok("faturas", "importar", card="B", due_date="2027-01-06", is_card=True, **sent(text))
    assert balance(ok)[1] == 4700


def test_another_account_with_the_same_values_is_not_skipped(ok: Any) -> None:
    head = "Data;Histórico;Valor;Saldo\n"
    days = [f"{day:02}/12/2026;Rendimento;0,05;1\n" for day in range(1, 11)]
    first = head + "05/12/2026;POSTO AZUL;-50,00;1\n10/12/2026;ACADEMIA;-100,00;1\n"
    ok("extrato", "importar", account="Nubank", **sent(first + "".join(days)))
    second = head + "05/12/2026;Pix para Maria;-50,00;1\n10/12/2026;ESCOLA;-100,00;1\n"
    lines = ok("extrato", "ler", **sent(second + "".join(days), "Itau.csv")).data.lines
    assert {li.state for li in lines} == {"new"}


def test_the_person_can_say_a_twin_is_new(ok: Any) -> None:
    ok("extrato", "importar", account="Nubank", **sent(NUBANK))
    lines = ok("extrato", "ler", **sent(NUBANK, "Azul.csv")).data.lines
    assert all(li.guessed and li.state == "imported" for li in lines)
    before = balance(ok)
    ok("extrato", "importar", account="Azul", apart=[2], **sent(NUBANK, "Azul.csv"))
    assert balance(ok) == (before[0], before[1] + 1250)


def test_a_card_file_may_have_the_previous_balance() -> None:
    card = "Data;Descrição;Valor\n01/12/2026;Saldo anterior;90,00\n02/12/2026;Cinema;30,00\n"
    assert not is_account(card.encode())


@pytest.mark.parametrize("note", ["Tênis cartão Nubank", "Tênis no crédito", "Pão, dinheiro"])
def test_what_was_paid_elsewhere_does_not_match(ok: Any, note: str) -> None:
    ok("financas", "add", description=note, amount=80, date="2026-12-02")
    assert ok("extrato", "ler", **sent(NUBANK)).data.lines[1].state == "new"
