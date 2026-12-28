"""Faturas: leitura do arquivo, análise e parcelas. Todos os dados são inventados.

FIXED_NOW é 17/11/2026.
"""

import base64
import io
import zipfile
from datetime import date, datetime
from typing import Any

import openpyxl
import pytest

from jarvis.core.errors import JarvisError
from jarvis.modules.cards.models import CardPreview, CardsOverview
from jarvis.modules.cards.reader import read_statement, signed_cents
from jarvis.modules.cards.sorting import merchant_of
from tests.conftest import FIXED_NOW, Dispatch

TODAY = date(2026, 11, 17)

NUBANK = """date,title,amount
2026-11-14,Loja Azul - Parcela 1/3,"50,00"
2026-11-13,Padaria Sol,"12,50"
2026-11-12,Ifd*Cantina Boa,"60,00"
2026-11-10,iFood,"40,00"
2026-11-09,Pagamento recebido,"- 1.300,00"
2026-11-09,Multa por fatura atrasada,"8,00"
2026-11-09,Juros por fatura atrasada - Conversão limite em saldo - 1/2,"2,00"
2026-11-08,Valor pendente do mês anterior,"300,00"
2026-11-07,Estorno Loja Verde,"- 30,00"
2026-11-01,Limite convertido em saldo na sua conta - 2/4,"100,00"
2026-11-01,Curso Lua - Parcela 5/6,"1.020,00"
"""
SPENT = 50_00 + 12_50 + 60_00 + 40_00 + 8_00 + 2_00 - 30_00 + 1020_00


def b64(data: str | bytes) -> str:
    return base64.b64encode(data.encode() if isinstance(data, str) else data).decode()


def xlsx(*sheets: list[list[Any]]) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.worksheets[0])
    for rows in sheets:
        sheet = book.create_sheet()
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def bring(
    dispatch: Dispatch, text: str = NUBANK, due: str = "2026-12-06", **more: Any
) -> CardsOverview:
    args = {"name": "Nubank.csv", "content": b64(text), "card": "Nubank", "due_date": due, **more}
    return ok(dispatch, "faturas", "importar", **args).data


def money(dispatch: Dispatch, month: str = "2026-11") -> list[tuple[str, str, int, str]]:
    items = ok(dispatch, "financas", "listar", month=month).data
    return [(i.kind.value, i.description, i.amount_cents, i.category) for i in items]


# --- O leitor ---


@pytest.mark.parametrize(
    ("cell", "cents"),
    [
        ("1.214,24", 121424),
        ("- 2.008,90", -200890),
        ("R$ 5", 500),
        ("-R$ 5,1", -510),
        ("(12,50)", -1250),
        ("1.234", 123400),
        ("12.5", 1250),
        ("1,234.56", 123456),
        (12.5, 1250),
        (-0.1, -10),
        (1234, 123400),
        ("abc", None),
        ("", None),
        (None, None),
        (True, None),
        (float("nan"), None),
        (float("inf"), None),
    ],
)
def test_amounts_with_sign(cell: object, cents: int | None) -> None:
    assert signed_cents(cell) == cents


def test_reads_the_name_the_due_date_and_the_installments() -> None:
    read = read_statement("Nubank_2026-12-06.csv", NUBANK.encode(), TODAY)
    assert (read.card, read.due_date) == ("Nubank", date(2026, 12, 6))
    assert len(read.lines) == 11 and read.skipped == []
    assert (read.lines[0].title, read.lines[0].installment) == ("Loja Azul", (1, 3))


def test_reads_a_spreadsheet_with_text_above_the_table() -> None:
    data = xlsx(
        [["Resumo"], ["Nada aqui"]],
        [
            ["Fatura do cartão final 1234"],
            ["Vencimento", datetime(2026, 12, 10)],
            [],
            ["Data", "Lançamento", "Categoria", "Parcela", "Valor (US$)", "Valor (R$)"],
            [datetime(2026, 11, 3), "LOJA X", "Vestuário", "2 de 5", 0, 80.4],
            ["28/12", "Mercearia Y", "", "Única", 0, "1.010,00"],
            ["05 nov", "Posto Z", "", None, 0, 100],
            ["", "Total", "", "", "", 1190.4],
        ],
    )
    read = read_statement("fatura-cartao.xlsx", data, TODAY)
    assert (read.card, read.due_date) == ("Cartão", date(2026, 12, 10))
    assert [(li.date.isoformat(), li.title, li.cents, li.installment) for li in read.lines] == [
        ("2026-11-03", "LOJA X", 8040, (2, 5)),
        ("2025-12-28", "Mercearia Y", 101000, None),  # sem ano: a última vez que passou
        ("2026-11-05", "Posto Z", 10000, None),
    ]
    assert read.skipped == ["Total"]


def test_semicolons_old_encoding_and_purchases_shown_as_negative() -> None:
    text = (
        "Data;Descrição;Valor\n"
        "03/11/2026;Açaí;-10,00\n04/11/26;Café;-5,00\n05/11/2026;Pagamento;900,00\n"
    )
    read = read_statement("x.csv", text.encode("cp1252"), TODAY)
    assert [(li.title, li.cents) for li in read.lines] == [
        ("Açaí", 1000),
        ("Café", 500),
        ("Pagamento", -90000),
    ]


def test_an_installment_with_the_original_date_counts_in_this_statement() -> None:
    text = (
        "data,descrição,valor\n2026-06-10,Sofá 05/10,100\n2026-11-02,Pão,5\n2026-11-08,Loja 08/11,9"
    )
    lines = read_statement("x.csv", text.encode(), TODAY).lines
    assert (lines[0].date, lines[0].installment) == (date(2026, 11, 2), (5, 10))
    # "08/11" repete a data da compra: não é a parcela 8 de 11.
    assert lines[2].installment is None


def bomb() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("xl/workbook.xml", b"0" * 61_000_000)
    return out.getvalue()


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"\xd0\xcf\x11\xe0old", "formato antigo"),
        (b"%PDF-1.7", "PDF ainda não"),
        (b"PK\x03\x04broken", "Não consegui abrir a planilha"),
        (b"\x00\x01\x02", "Não consegui ler"),
        (b"a,b,c\n1,2,3", "Não achei a tabela"),
        (b"data,titulo,valor\n", "sem nenhuma compra"),
        (b"data,titulo,valor\n" + b"2026-11-01,x,1\n" * 5001, "grande demais"),
    ],
)
def test_says_what_is_wrong_with_the_file(data: bytes, message: str) -> None:
    with pytest.raises(JarvisError, match=message):
        read_statement("x", data, TODAY)


def test_refuses_a_small_file_that_unpacks_into_a_huge_one() -> None:
    data = bomb()
    assert len(data) < 100_000
    with pytest.raises(JarvisError, match="grande demais"):
        read_statement("x.xlsx", data, TODAY)


def test_the_same_place_with_different_spellings() -> None:
    assert merchant_of("Fs Casa Boa")[0] == merchant_of("FSCASABOALTDA")[0]
    assert merchant_of("Pag*Doceria Lua")[1] == "Doceria Lua"
    assert merchant_of("Ifd*Cantina Boa") == ("ifood", "iFood")
    assert merchant_of("Drogaria Sul 0123")[0] == merchant_of("Drogaria Sul 77")[0]


# --- Do arquivo às finanças ---


def test_preview_writes_nothing(dispatch: Dispatch) -> None:
    ok(dispatch, "financas", "add", description="Pão", amount=12.5, date="2026-11-14")
    data: CardPreview = ok(
        dispatch, "faturas", "ler", name="Nubank_2026-12-06.csv", content=b64(NUBANK)
    ).data
    assert data.spent_cents == SPENT and data.due_date == date(2026, 12, 6)
    assert data.repeated == ["Pão"]
    assert ok(dispatch, "faturas", "resumo").data.current is None
    assert len(money(dispatch)) == 1


def test_only_what_is_spending_goes_to_finances(dispatch: Dispatch) -> None:
    now = bring(dispatch).current
    assert now is not None
    assert now.spent_cents == SPENT
    assert (now.fees_cents, now.refunds_cents, now.loan_cents) == (10_00, 30_00, 100_00)
    assert (now.previous_cents, now.paid_cents) == (300_00, 1300_00)
    items = money(dispatch)
    assert len(items) == 8  # fora: pagamento, saldo anterior e limite convertido
    assert ("expense", "Loja Azul (1/3)", 50_00, "compras") in items
    assert ("income", "Estorno: Loja Verde", 30_00, "compras") in items
    assert ("expense", "Multa por fatura atrasada", 8_00, "juros e multas") in items


def test_what_was_already_launched_is_not_repeated(dispatch: Dispatch) -> None:
    ok(
        dispatch, "financas", "add",
        description="Café da manhã", amount=12.5, category="lanche", date="2026-11-15",
    )  # fmt: skip
    data = bring(dispatch)
    assert [i[2] for i in money(dispatch)].count(12_50) == 1
    assert data.current is not None
    assert "lanche" in [c.category for c in data.current.categories]
    # Apagar a fatura leva só o que ela criou.
    ok(dispatch, "faturas", "remover", id=data.current.id)
    assert [i[1] for i in money(dispatch)] == ["Café da manhã"]


def test_bringing_an_open_statement_again_adds_only_the_difference(dispatch: Dispatch) -> None:
    bring(dispatch)
    before = money(dispatch)
    ok(dispatch, "faturas", "classificar", merchant="padariasol", category="café")
    again = NUBANK.replace('2026-11-12,Ifd*Cantina Boa,"60,00"\n', "")
    again += '2026-11-16,Livraria Mar,"35,00"\n'
    args = {"name": "x.csv", "content": b64(again), "card": "nubank", "due_date": "2026-12-06"}
    response = ok(dispatch, "faturas", "importar", **args)
    assert response.message == "Fatura Nubank atualizada: 1 linha nova."
    assert len(response.data.statements) == 1
    after = money(dispatch)
    assert len(after) == len(before)
    assert ("expense", "Livraria Mar", 35_00, "educação") in after
    assert ("expense", "Padaria Sol", 12_50, "café") in after
    assert not any(cents == 60_00 for _, _, cents, _ in after)


def test_a_transaction_removed_by_hand_does_not_come_back(dispatch: Dispatch) -> None:
    bring(dispatch)
    padaria = next(
        i for i in ok(dispatch, "financas", "listar").data if i.description == "Padaria Sol"
    )
    ok(dispatch, "financas", "remover", id=padaria.id)
    bring(dispatch)
    assert "Padaria Sol" not in [i[1] for i in money(dispatch)]


def test_corrections_teach_the_next_statement(dispatch: Dispatch) -> None:
    bring(dispatch)
    # Pela tela da fatura e também por Finanças.
    ok(dispatch, "faturas", "classificar", merchant="lojaazul", category="presentes")
    padaria = next(
        i for i in ok(dispatch, "financas", "listar").data if i.description == "Padaria Sol"
    )
    ok(dispatch, "financas", "editar", id=padaria.id, category="padoca")
    text = "date,title,amount\n2026-12-10,LOJA AZUL,10\n2026-12-11,Padaria Sol,5\n"
    data = bring(dispatch, text, due="2027-01-06")
    assert data.current is not None
    assert {m.name: m.category for m in data.current.merchants} == {
        "LOJA AZUL": "presentes",
        "Padaria Sol": "padoca",
    }


def test_a_place_can_leave_and_return_to_the_spending(dispatch: Dispatch) -> None:
    bring(dispatch)
    out = ok(dispatch, "faturas", "classificar", merchant="cursolua", category=None).data
    assert (out.current.spent_cents, out.current.aside_cents) == (SPENT - 1020_00, 1020_00)
    assert not any("Curso Lua" in i[1] for i in money(dispatch))
    # O que não é gasto da pessoa também não pesa nos próximos meses.
    assert out.upcoming[0].purchases_cents == 50_00
    back = ok(dispatch, "faturas", "classificar", merchant="cursolua", category="educação").data
    assert back.current.spent_cents == SPENT
    assert ("expense", "Curso Lua (5/6)", 1020_00, "educação") in money(dispatch)
    assert not dispatch("faturas", "classificar", merchant="nada", category="x").ok


def test_reminder_to_pay_is_created_once(dispatch: Dispatch) -> None:
    bring(dispatch, remind=True)
    bring(dispatch, remind=True)
    tasks = ok(dispatch, "tarefas", "listar").data
    assert [(t.title, t.due_date) for t in tasks] == [("Pagar a fatura Nubank", date(2026, 12, 6))]
    older = "date,title,amount\n2026-10-20,Padaria Sol,9.00\n"
    bring(dispatch, older, due="2026-11-06", remind=True)  # já venceu: não cria tarefa atrasada
    assert len(ok(dispatch, "tarefas", "listar").data) == 1


# --- Os próximos meses ---


def test_upcoming_months_come_from_the_installments_left(dispatch: Dispatch) -> None:
    data = bring(dispatch)
    assert [(m.month, m.purchases_cents, m.loan_cents, m.count) for m in data.upcoming] == [
        ("2027-01", 50_00 + 1020_00, 100_00, 3),
        ("2027-02", 50_00, 100_00, 2),
    ]
    assert [(p.name, p.installment, p.installments, p.last_month) for p in data.plans] == [
        ("Curso Lua", 5, 6, "2027-01"),
        ("Limite convertido em saldo na sua conta", 2, 4, "2027-02"),
        ("Loja Azul", 1, 3, "2027-02"),
    ]


def test_each_card_counts_from_its_newest_statement(dispatch: Dispatch) -> None:
    head = "date,title,amount\n"
    bring(dispatch, head + "2026-10-10,Sofá - Parcela 1/4,100\n", due="2026-11-06")
    bring(dispatch, head + "2026-11-10,Sofá - Parcela 2/4,100\n", due="2026-12-06")
    data = bring(dispatch, head + "2026-11-10,Mesa 1/2,30\n", due="2026-12-20", card="Outro")
    assert [(m.month, m.total_cents) for m in data.upcoming] == [
        ("2027-01", 130_00),
        ("2027-02", 100_00),
    ]


def test_answers_about_a_month_ahead(dispatch: Dispatch) -> None:
    bring(dispatch)
    text = ok(dispatch, "faturas", "resumo", month="2027-02").message
    assert "PREVISTO em parcelas já assumidas: R$ 150,00 (2 parcelas)" in text


# --- Os avisos ---


def titles(data: CardsOverview, group: str) -> list[str]:
    return [i.title for i in data.insights if i.group == group]


def test_insights_say_what_costs_and_what_could_go(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "definir_orcamento", category="alimentação", limit=100)
    data = bring(dispatch)
    assert titles(data, "attention") == [
        "Atraso custou R$ 10,00",
        "R$ 400,00 não são compras deste mês",
        "1 parcelamento novo: R$ 150,00 no total",
        "Alimentação: R$ 12,50 acima do limite",
    ]
    assert titles(data, "review") == ["2 pedidos de delivery: R$ 100,00"]


def test_many_small_purchases_and_big_ones(dispatch: Dispatch) -> None:
    rows = "".join(f"2026-11-{day:02},Vendinha,8\n" for day in range(1, 8))
    data = bring(
        dispatch,
        f"date,title,amount\n{rows}2026-11-10,Mercado Rio,400\n2026-11-11,Assinatura TV,30\n",
    )
    assert titles(data, "attention") == ["1 compra bem maior que as outras: R$ 400,00"]
    assert titles(data, "review") == [
        "1 assinatura: R$ 30,00 por mês",
        "7 compras pequenas em Vendinha: R$ 56,00",
    ]


def test_usual_spending_needs_two_statements_before(dispatch: Dispatch) -> None:
    head = "date,title,amount\n"
    bring(dispatch, head + "2026-08-10,Mercado Rio,100\n", due="2026-09-06")
    second = bring(dispatch, head + "2026-09-10,Mercado Rio,102\n", due="2026-10-06")
    assert titles(second, "attention") == []
    third = bring(dispatch, head + "2026-10-10,Mercado Rio,300\n", due="2026-11-06")
    assert titles(third, "attention") == ["Mercado: R$ 199,00 acima do normal"]


def test_what_the_ai_receives(dispatch: Dispatch, registry: Any, db: Any, settings: Any) -> None:
    from jarvis.core.module import Context

    ctx = Context.create(db, settings.zone, FIXED_NOW)
    module = registry.get("faturas")
    assert module.ai_context(ctx) is None
    bring(dispatch)
    assert "01/2027 R$ 1.170,00, 02/2027 R$ 150,00" in module.ai_context(ctx)


# --- Contas fixas e a fatura ---

CARD = """date,title,amount
2026-11-14,NETFLIX.COM,"44,90"
2026-11-12,Enel Distribuicao,"97,00"
2026-11-10,Padaria Sol,"12,50"
"""


def test_bill_paid_by_hand_is_not_charged_twice(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "nova_conta", name="Enel", amount=90, day=20)
    ok(dispatch, "planejamento", "pagar_conta", bill="enel")
    args = {"name": "a.csv", "content": b64(CARD), "due_date": "2026-12-06"}
    assert ok(dispatch, "faturas", "ler", **args).data.repeated == ["Enel"]
    bring(dispatch, CARD)
    assert sorted(m[1] for m in money(dispatch)) == ["Enel", "NETFLIX.COM", "Padaria Sol"]
    # A fatura também conta com esse lançamento: reabrir a conta não o apaga.
    ok(dispatch, "planejamento", "desfazer_pagamento", bill="enel")
    assert len(money(dispatch)) == 3


def test_statement_pays_a_bill_with_a_similar_name(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "nova_conta", name="Netflix", amount=44, day=20, on_card=True)
    assert ok(dispatch, "planejamento", "em_aberto").data == []  # não pede "Paguei"
    bring(dispatch, CARD)
    paid = ok(dispatch, "planejamento", "panorama").data.bills[0]
    assert (paid.paid_cents, paid.on_card) == (4490, True)
    assert not dispatch("planejamento", "pagar_conta", bill="netflix").ok


def test_offers_the_subscription_and_the_next_statement(dispatch: Dispatch) -> None:
    bring(dispatch, CARD)
    offers = ok(dispatch, "sugestoes", "listar").data
    assert len(offers) == 1 and "parece uma assinatura" in offers[0].title
    ok(dispatch, "sugestoes", "aceitar", key=offers[0].key)
    december = ok(dispatch, "planejamento", "panorama", month="2026-12").data.bills[0]
    assert december.on_card and december.day == 14
    later = datetime(2026, 12, 30, 15, tzinfo=FIXED_NOW.tzinfo)
    links = [s.link for s in ok(dispatch, "sugestoes", "listar", now=later).data]
    assert links == ["/faturas"]


# --- Contas que não podem dobrar ---


def test_payments_and_refunds_do_not_flip_the_signs() -> None:
    text = """date,title,amount
2026-11-03,Pagamento recebido,-500.00
2026-11-04,Estorno Amazon,-50.00
2026-11-05,Padaria,30.00
"""
    read = read_statement("Nubank.csv", text.encode(), TODAY, date(2026, 12, 5))
    assert [li.cents for li in read.lines] == [-500_00, -50_00, 30_00]


def test_the_same_statement_does_not_enter_twice(dispatch: Dispatch) -> None:
    bring(dispatch)
    before = money(dispatch)
    for more in ({"due": "2026-12-07"}, {"card": "Roxinho"}):
        args = {"name": "a.csv", "content": b64(NUBANK), "card": "Nubank", "due_date": "2026-12-06"}
        args.update({"due_date": more["due"]} if "due" in more else more)
        refused = dispatch("faturas", "importar", **args)
        assert not refused.ok and "já foi trazida: Nubank, vence 06/12/2026" in refused.message
    assert money(dispatch) == before
    bring(dispatch)  # a mesma de novo só atualiza
    assert money(dispatch) == before


def test_a_place_brought_back_finds_the_manual_entry(dispatch: Dispatch) -> None:
    ok(dispatch, "financas", "add", description="Pão", amount=12.5, date="2026-11-13")
    bring(dispatch)
    ok(dispatch, "faturas", "classificar", merchant="padariasol", category=None)
    ok(dispatch, "faturas", "classificar", merchant="padariasol", category="mercado")
    found = [(name, category) for _, name, cents, category in money(dispatch) if cents == 12_50]
    assert found == [("Pão", "mercado")]


def test_pix_is_not_the_card(dispatch: Dispatch) -> None:
    ok(dispatch, "financas", "add", description="Pão (pix)", amount=12.5, date="2026-11-13")
    bring(dispatch)
    assert len([m for m in money(dispatch) if m[2] == 12_50]) == 2


def test_a_bill_paid_across_the_month_is_not_charged_again(dispatch: Dispatch) -> None:
    then = datetime.fromisoformat("2026-11-01T15:00:00+00:00")
    now = datetime.fromisoformat("2026-12-10T15:00:00+00:00")
    ok(dispatch, "planejamento", "nova_conta", name="Academia", amount=100, day=30, now=then)
    ok(dispatch, "planejamento", "pagar_conta", bill="Academia", month="2026-11", amount=110,
       date="2026-12-03", now=now)  # fmt: skip
    text = "date,title,amount\n2026-12-01,ACADEMIA FIT,100.00\n2026-12-02,Padaria,10.00\n"
    bring(dispatch, text, due="2027-01-06", now=now)
    assert [m[2] for m in money(dispatch, "2026-12")] == [110_00, 10_00]


def test_a_subscription_that_went_up(dispatch: Dispatch) -> None:
    def month(number: int, stream: str, gym: str, market: str) -> CardsOverview:
        day = f"2026-{number:02}-10"
        text = (
            f"date,title,amount\n{day},Netflix.com,{stream}\n{day},Clube Azul,{gym}\n"
            f"{day},Mercado Sol,{market}\n{day},Spotify,20.00\n"
        )
        return bring(dispatch, text, f"2026-{number + 1:02}-06")

    month(8, "44.90", "80.00", "100.00")
    second = month(9, "44.90", "80.00", "150.00")
    assert not any("car" in i.title for i in second.insights if i.group == "attention")
    third = month(10, "59.90", "90.00", "190.00")
    (risen,) = [i for i in third.insights if "mais cara" in i.title]
    # O mercado muda todo mês: não é um preço que subiu.
    assert risen.title == "2 cobranças ficaram R$ 25,00 mais caras por mês"
    assert "Netflix.com de R$ 44,90 para R$ 59,90, Clube Azul" in risen.detail
    assert risen.detail.endswith("Em um ano, R$ 300,00 a mais.")


def test_the_same_charge_twice_on_a_day(dispatch: Dispatch) -> None:
    text = (
        "date,title,amount\n2026-11-10,Loja Azul,50.00\n2026-11-10,Loja Azul,50.00\n"
        "2026-11-10,Cafe Sol,6.00\n2026-11-10,Cafe Sol,6.00\n"
        "2026-11-11,Loja Verde,70.00\n2026-11-11,Loja Verde,70.00\n"
        "2026-11-12,Estorno de Loja Verde,-70.00\n"
    )
    found = [i for i in bring(dispatch, text).insights if "repetida" in i.title]
    assert [i.title for i in found] == ["Cobrança repetida? R$ 50,00"]
    assert found[0].detail.startswith("2 de R$ 50,00 em Loja Azul, 10/11.")


# --- Quanto pagar ---


def test_what_there_is_to_pay_includes_the_money_advanced(dispatch: Dispatch) -> None:
    preview = ok(dispatch, "faturas", "ler", name="Nubank_2026-12-06.csv", content=b64(NUBANK)).data
    assert preview.total_cents == SPENT + 100_00
    data = bring(dispatch)
    now = data.current
    assert now is not None
    assert (now.spent_cents, now.total_cents, now.counted_cents) == (
        SPENT, SPENT + 100_00, SPENT + 100_00,
    )  # fmt: skip
    assert now.pending_cents == 300_00  # já sem o que foi pago
    assert data.statements[0].total_cents == SPENT + 100_00
    said = ok(dispatch, "faturas", "resumo").message
    assert "R$ 1.262,50 a pagar, com R$ 1.162,50 de gasto" in said
    assert "R$ 300,00 pendentes do mês anterior" in said


@pytest.mark.parametrize(("paid", "pending"), [("2.000,00", 0), ("1.500,00", 500_00)])
def test_the_whole_previous_balance_is_paid_by_the_payment(
    dispatch: Dispatch, paid: str, pending: int
) -> None:
    text = (
        'date,title,amount\n2026-11-14,Loja Azul,"50,00"\n2026-11-08,Saldo anterior,"2.000,00"\n'
        f'2026-11-09,Pagamento recebido,"- {paid}"\n'
    )
    now = bring(dispatch, text).current
    assert now is not None
    assert (now.total_cents, now.pending_cents) == (50_00, pending)


def test_the_total_can_be_what_the_bank_shows(dispatch: Dispatch) -> None:
    now = bring(dispatch).current
    assert now is not None
    before = money(dispatch)
    fixed = ok(dispatch, "faturas", "corrigir_total", id=now.id, amount="1.262,57").data
    assert fixed.current.total_cents == fixed.statements[0].total_cents == 1262_57
    assert (fixed.current.counted_cents, fixed.current.spent_cents) == (1262_50, SPENT)
    assert money(dispatch) == before
    # O mesmo arquivo de novo não perde a correção; um arquivo que cresceu, sim.
    again = bring(dispatch).current
    assert again is not None and again.total_cents == 1262_57
    grown = bring(dispatch, NUBANK + '2026-11-15,Padaria Sol,"10,00"\n').current
    assert grown is not None and grown.total_cents == 1272_50
    ok(dispatch, "faturas", "corrigir_total", id=now.id, amount="1.300,00")
    back = ok(dispatch, "faturas", "corrigir_total", id=now.id, amount=None).data
    assert back.current.total_cents == 1272_50
    assert not dispatch("faturas", "corrigir_total", id=999, amount="10").ok
