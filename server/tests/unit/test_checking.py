"""Conferir a fatura com o banco: o que está conferido e o que explica a diferença. Tudo inventado.

FIXED_NOW é 17/11/2026.
"""

from typing import Any

import pytest

from jarvis.modules.cards.models import CardsOverview, Statement
from tests.conftest import Dispatch
from tests.unit.test_cards import NUBANK, b64, bring, money, ok

COUNTED = 1262_50  # a soma de NUBANK, sem o pagamento e sem o que ficou do mês anterior


def current(data: CardsOverview) -> Statement:
    assert data.current is not None
    return data.current


def fatura(*lines: str) -> str:
    return "date,title,amount\n" + "\n".join(lines) + "\n"


def test_the_bank_total_proves_the_file(dispatch: Dispatch) -> None:
    assert not current(bring(dispatch)).checked
    now = current(bring(dispatch, bank_total="1.262,50"))
    assert (now.checked, now.total_cents, now.clues) == (True, COUNTED, [])
    # O mesmo arquivo de novo continua conferido; um que cresceu, não.
    assert current(bring(dispatch)).checked
    assert not current(bring(dispatch, NUBANK + '2026-11-15,Padaria Sol,"10,00"\n')).checked


def test_checking_later_and_undoing(dispatch: Dispatch) -> None:
    id = current(bring(dispatch)).id
    said = ok(dispatch, "faturas", "corrigir_total", id=id, amount="1.262,50")
    assert said.message == "Fatura Nubank: confere com o banco."
    assert said.data.current.checked
    assert not ok(dispatch, "faturas", "corrigir_total", id=id, amount=None).data.current.checked


@pytest.mark.parametrize(
    ("bank", "clue"),
    [
        ("1.562,50", "ficou do mês anterior: R$ 300,00"),
        ("1.292,50", "Estorno Loja Verde"),  # o banco ainda não descontou
        ("1.222,50", "iFood"),  # uma linha que o banco não contou
        ("1.237,50", "o dobro de “Padaria Sol”"),
    ],
)
def test_a_line_explains_the_difference(dispatch: Dispatch, bank: str, clue: str) -> None:
    now = current(bring(dispatch, bank_total=bank))
    assert now.checked and now.counted_cents == COUNTED
    assert any(clue in c for c in now.clues), now.clues


def test_no_clue_is_better_than_a_guess(dispatch: Dispatch) -> None:
    now = current(bring(dispatch, bank_total="1.777,77"))
    assert (now.clues, now.total_cents) == ([], 1777_77)


OCTOBER = fatura('2026-10-03,Curso Lua - Parcela 2/6,"90,00"', '2026-10-04,Mercado,"20,00"')


def test_an_expected_installment_that_did_not_come(dispatch: Dispatch) -> None:
    bring(dispatch, OCTOBER, due="2026-11-06")
    data = bring(dispatch, fatura('2026-11-04,Mercado,"30,00"'), bank_total="120,00")
    assert data.insights[0].title == "1 parcela esperada não veio: R$ 90,00"
    assert "Curso Lua 3/6" in data.insights[0].detail
    assert any("Curso Lua 3/6" in c for c in current(data).clues)


@pytest.mark.parametrize(
    "line",
    [
        '2026-11-03,Curso Lua - Parcela 3/6,"90,00"',
        '2026-11-03,CURSOLUA SAO PAULO - Parcela 3/6,"90,01"',  # o PDF escreve de outro jeito
    ],
)
def test_the_installment_came(dispatch: Dispatch, line: str) -> None:
    bring(dispatch, OCTOBER, due="2026-11-06")
    data = bring(dispatch, fatura(line, '2026-11-04,Mercado,"30,00"'))
    assert not [i for i in data.insights if "esperada" in i.title]


def test_only_the_month_before_counts(dispatch: Dispatch) -> None:
    """Sem a fatura do mês passado, a parcela 3 pode ter vindo nela."""
    bring(dispatch, OCTOBER, due="2026-10-06")
    data = bring(dispatch, fatura('2026-11-04,Mercado,"30,00"'))
    assert not [i for i in data.insights if "esperada" in i.title]


def test_the_same_statement_from_a_pdf_and_a_csv_is_one(dispatch: Dispatch) -> None:
    bring(dispatch)
    before = money(dispatch)
    other = NUBANK.replace("Padaria Sol", "PADARIASOL SAO PAULO").replace("Curso Lua", "CURSOLUA")
    args: dict[str, Any] = {"name": "x.csv", "content": b64(other), "due_date": "2026-12-06"}
    again = dispatch("faturas", "importar", card="Roxo", **args)
    assert not again.ok and "já foi trazida" in again.message
    assert money(dispatch) == before


def test_the_same_places_next_month_are_another_statement(dispatch: Dispatch) -> None:
    """Só parcelas, com a data da compra repetida: cada mês é uma fatura."""
    for number, due in ((2, "2026-11-06"), (3, "2026-12-06")):
        text = fatura(*(f'2026-09-0{d},Loja {d} - Parcela {number}/6,"{d}0,00"' for d in (1, 2, 3)))
        bring(dispatch, text, due=due)
    assert len(ok(dispatch, "faturas", "resumo").data.statements) == 2
