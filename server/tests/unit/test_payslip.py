"""Holerite → rascunho do salário. A IA é falsa: aqui se testa o que o código faz com a leitura."""

import base64
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.assistant.payslip import Payslip, read_payslip
from jarvis.core.config import Settings
from jarvis.core.errors import JarvisError
from tests.conftest import Dispatch
from tests.pdfs import make_pdf, table
from tests.unit.test_payroll import now, ok
from tests.unit.test_receipt import HEADERS, JPEG, Reader

LINES = [
    ("Salário", "8.000,00", ""),
    ("Hora extra 50%", "240,00", ""),
    ("I.N.S.S.", "", "951,63"),
    ("I.R.R.F.", "", "899,10"),
    ("Plano de saúde", "", "180,00"),
    ("Previdência privada", "", "400,00"),
    ("Adiant. salarial", "", "2.000,00"),
]
PDF = make_pdf(
    [
        (40, 30, "Recibo de pagamento de salário, novembro de 2026, 200 horas"),
        *table(60, [40, 300, 450], *[list(line) for line in LINES]),
        *table(200, [40, 300, 450], ["Totais", "8.240,00", "4.430,73"], ["Líquido", "3.809,27"]),
        (40, 240, "Salário base 8.000,00"),
    ]
)


def items(column: int) -> list[dict[str, str]]:
    return [{"nome": line[0], "valor": line[column]} for line in LINES if line[column]]


def read(data: bytes = PDF, **changed: Any) -> Payslip:
    said: dict[str, Any] = {
        "holerite": True,
        "deitada": False,
        "mes": "Novembro de 2026",
        "salario_base": "8.000,00",
        "horas_mes": "200",
        "vencimentos": items(1),
        "descontos": items(2),
        "total_vencimentos": "8.240,00",
        "total_descontos": "4.430,73",
        "liquido": "3.809,27",
        **changed,
    }
    return read_payslip(Reader(**said), data)


def test_the_code_sorts_and_adds() -> None:
    slip = read()
    assert (slip.month, slip.gross_cents, slip.weekly_hours) == ("2026-11", 8000_00, 40)
    assert (slip.pension_cents, slip.pension_rate, slip.other_cents) == (400_00, 500, 180_00)
    # O adiantamento já caiu na conta: não é desconto de verdade.
    assert (slip.net_cents, slip.advance_cents, slip.received_cents) == (3809_27, 2000_00, 5809_27)
    assert slip.taxed and slip.usual and slip.checked and len(slip.lines) == 7


def test_a_number_that_is_not_in_the_file_is_dropped() -> None:
    made_up = [*items(2), {"nome": "Sindicato", "valor": "77,77"}]
    slip = read(descontos=made_up, salario_base="9.999,99")
    assert "Sindicato" not in [line.name for line in slip.lines]
    assert slip.gross_cents == 8000_00  # sem o base, vale a linha do salário
    assert not read(JPEG, descontos=made_up).checked  # numa foto, quem denuncia é a soma


def test_a_forgotten_line_is_noticed() -> None:
    assert not read(descontos=items(2)[1:]).checked


@pytest.mark.parametrize("name", ["13º salário integral", "Férias", "1/3 de férias", "PLR 2026"])
def test_vacation_and_bonus_are_not_a_common_month(name: str) -> None:
    assert not read(JPEG, vencimentos=[*items(1), {"nome": name, "valor": "1,00"}]).usual


@pytest.mark.parametrize(
    ("written", "month"),
    [("12/2026", "2026-12"), ("DEZ/2026", "2026-12"), ("março de 2026", "2026-03"), ("", None)],
)
def test_month(written: str, month: str | None) -> None:
    assert read(mes=written).month == month


def test_refuses_what_it_is_not() -> None:
    with pytest.raises(JarvisError, match="Não achei um holerite"):
        read(holerite=False)
    with pytest.raises(JarvisError, match="PDF ou uma foto"):
        read(b"nada")
    with pytest.raises(JarvisError, match="Não consegui ler o salário"):
        read(salario_base="", vencimentos=[])
    assert read(JPEG, deitada=True).sideways


def test_the_ai_gets_the_text_and_the_page() -> None:
    model = Reader(holerite=True, salario_base="8.000,00")
    read_payslip(model, PDF)
    assert base64.b64decode(model.image).startswith(b"\x89PNG")


def test_route(settings: Settings) -> None:
    model = Reader(holerite=True, salario_base="8.000,00")
    with TestClient(create_app(settings, model=model)) as client:
        assert client.post("/api/assistant/payslip", content=PDF).status_code == 401
        answer = client.post("/api/assistant/payslip", content=PDF, headers=HEADERS)
        assert answer.status_code == 200 and answer.json()["data"]["gross_cents"] == 8000_00
    with TestClient(create_app(settings)) as client:
        answer = client.post("/api/assistant/payslip", content=PDF, headers=HEADERS)
        assert answer.status_code == 400 and "à mão" in answer.json()["message"]


def test_saving_keeps_the_terms_and_what_was_paid(dispatch: Dispatch) -> None:
    values: dict[str, Any] = {"gross": "8.000,00", "weekly_hours": 40, "pension_percent": "5"}
    saved = now(
        ok(dispatch, "holerite", month="2026-10", from_month="2026-10", actual="5.809,27", **values)
    )
    assert (saved.month, saved.actual_cents) == ("2026-10", 5809_27)
    today = now(ok(dispatch, "ver"))  # vale também para o mês de hoje
    assert (today.month, today.terms.gross_cents) == ("2026-11", 8000_00)
    assert today.actual_cents is None


def test_saving_is_all_or_nothing(dispatch: Dispatch) -> None:
    # As horas faltam: nem o salário nem o valor do mês ficam.
    assert not dispatch("salario", "holerite", gross="8.000,00", actual="5.000,00").ok
    assert ok(dispatch, "ver").current is None
