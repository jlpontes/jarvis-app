from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from jarvis.core.command import Response
from jarvis.modules.finance.money import format_brl, parse_amount
from tests.conftest import Dispatch


def data(response: Response[Any]) -> Any:
    assert response.ok, response.message
    return response.data


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("32,50", "32.50"),
        ("32.5", "32.50"),
        ("R$ 1.234,56", "1234.56"),
        ("1.234", "1234.00"),  # em português, ponto de milhar
        ("1.234.567", "1234567.00"),
        ("1234.56", "1234.56"),
        (32, "32.00"),
        (32.5, "32.50"),
        (100.0, "100.00"),
        (0.1 + 0.2, None),  # 0.30000000000000004
        (3000, "3000.00"),
        ("0", None),
        ("-5", None),
        (-5, None),
        ("abc", None),
        ("1,234,567", None),
        ("1.23,4", None),
        ("32,555", None),
        (True, None),
        (None, None),
        (float("nan"), None),
        (float("inf"), None),
        ("99999999999999", None),
    ],
)
def test_parse_amount(value: object, expected: str | None) -> None:
    if expected is None:
        with pytest.raises(ValueError):
            parse_amount(value)
    else:
        assert parse_amount(value) == Decimal(expected)
        # O valor sai em JSON como texto e volta: precisa continuar igual.
        assert parse_amount(str(parse_amount(value))) == Decimal(expected)


@pytest.mark.parametrize(
    ("cents", "text"),
    [(5, "R$ 0,05"), (123456, "R$ 1.234,56"), (-3250, "-R$ 32,50"), (100000000, "R$ 1.000.000,00")],
)
def test_format_brl(cents: int, text: str) -> None:
    assert format_brl(cents) == text


def test_add_expense_defaults(dispatch: Dispatch) -> None:
    response = dispatch("financas", "add", description="  Almoço ", amount="32,50")
    item = data(response)
    assert (item.kind, item.amount_cents, item.description) == ("expense", 3250, "Almoço")
    assert (item.category, item.date.isoformat()) == ("alimentação", "2026-11-17")
    assert "R$ 32,50" in response.message


def test_kind_and_category_are_normalized(dispatch: Dispatch) -> None:
    item = data(
        dispatch("financas", "add", description="x", amount=1, kind="Receita", category=" Salário ")
    )
    assert (item.kind, item.category) == ("income", "salário")


def test_summary_only_counts_the_month(dispatch: Dispatch) -> None:
    def add(**args: Any) -> None:
        data(dispatch("financas", "add", **args))

    add(description="salário", amount=3000, kind="income", category="salário")
    add(description="feira", amount="100,10", category="mercado")
    add(description="pão", amount="0,20", category="mercado")
    add(description="uber", amount=20, category="transporte")
    add(description="outro mês", amount=999, category="mercado", date="2026-10-31")
    summary = data(dispatch("financas", "resumo"))
    assert summary.month == "2026-11"
    assert (summary.income_cents, summary.expense_cents) == (300000, 12030)
    assert summary.balance_cents == 287970
    assert [(c.category, c.total_cents) for c in summary.categories] == [
        ("mercado", 10030),
        ("transporte", 2000),
    ]
    assert data(dispatch("financas", "resumo", month="2026-10")).expense_cents == 99900


def test_month_uses_local_timezone(dispatch: Dispatch) -> None:
    # 01/12 às 01:00 UTC ainda é 30/11 em São Paulo.
    late = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    item = data(dispatch("financas", "add", now=late, description="x", amount=1))
    assert item.date.isoformat() == "2026-11-30"


def test_list_is_newest_first(dispatch: Dispatch) -> None:
    for day in ("2026-11-02", "2026-11-10", "2026-11-05"):
        dispatch("financas", "add", description=day, amount=1, date=day)
    listed = data(dispatch("financas", "listar", month="2026-11"))
    assert [t.description for t in listed] == ["2026-11-10", "2026-11-05", "2026-11-02"]


def test_edit_changes_only_what_was_sent(dispatch: Dispatch) -> None:
    item = data(dispatch("financas", "add", description="x", amount=10, category="lazer"))
    edited = data(dispatch("financas", "editar", id=f"#{item.id}", amount="12,34"))
    assert (edited.amount_cents, edited.description, edited.category) == (1234, "x", "lazer")
    assert data(dispatch("financas", "listar")) == [edited]


def test_edit_rejects_empty(dispatch: Dispatch) -> None:
    item = data(dispatch("financas", "add", description="x", amount=10))
    assert not dispatch("financas", "editar", id=item.id).ok
    assert not dispatch("financas", "editar", id=item.id, amount=None).ok


def test_remove(dispatch: Dispatch) -> None:
    item = data(dispatch("financas", "add", description="x", amount=10))
    assert dispatch("financas", "remover", id=item.id).ok
    assert not dispatch("financas", "remover", id=item.id).ok


@pytest.mark.parametrize("month", ["2026-13", "11/2026", "2026-1", ""])
def test_invalid_month(dispatch: Dispatch, month: str) -> None:
    assert not dispatch("financas", "resumo", month=month).ok


def test_description_with_sql_is_just_text(dispatch: Dispatch) -> None:
    evil = "'; DROP TABLE transactions; --"
    dispatch("financas", "add", description=evil, amount=1)
    assert data(dispatch("financas", "listar"))[0].description == evil


def test_categories_put_used_first(dispatch: Dispatch) -> None:
    dispatch("financas", "add", description="x", amount=1, category="pets")
    names = data(dispatch("financas", "categorias"))
    assert names[0] == "pets" and "mercado" in names


def test_risky_actions_need_ok() -> None:
    """A regra combinada: consultar e criar é livre; mudar ou apagar pede o ok."""
    from jarvis.modules import build_registry

    free = {
        f"{module.name}.{info.name}"
        for module in build_registry().list()
        for info in module.actions()
        if not info.needs_ok
    }
    assert {n for n in free if not n.startswith("mac.")} == {
        "tarefas.add",
        "tarefas.entender",
        "financas.buscar",
        "extrato.listar",
        "extrato.ler",
        "tarefas.listar",
        "financas.add",
        "financas.listar",
        "financas.resumo",
        "mes.resumo",
        "busca.sentido",
        "evolucao.ver",
        "metas.anotar",
        "metas.criar",
        "metas.historico",
        "metas.listar",
        "metas.passo",
        "financas.categorias",
        "avisos.resumo",
        "avisos.configuracao",
        "avisos.listar",
        "avisos.testar",
        "rotina.dia",
        "rotina.semana",
        "rotina.registrar",
        "rotina.modo",  # trocar o modo do dia é livre: o plano pede um toque ou a voz
        "rotina.configuracao",
        "foco.agora",
        "foco.comecar",
        "foco.terminar",
        "foco.descartar",
        "agenda.ver",
        "agenda.criar",
        "agenda.faltar",
        "agenda.faltas",
        "agenda.atualizar",
        "planejamento.panorama",
        "planejamento.em_aberto",
        "planejamento.nova_conta",
        "planejamento.pagar_conta",
        "faturas.resumo",
        "faturas.ler",
        "atividade.listar",
        "tela.ver",
        "tela.guardar",
        "entrada.reconhecer",  # só lê o PDF que a pessoa mandou
        "investimentos.juros",
        "investimentos.resumo",
        "salario.simular",
        "salario.ver",
        "investimentos.novo",
        "investimentos.movimentar",
        "investimentos.atualizar",
        "aprendizado.anotar",
        "memoria.guardar",
        "memoria.listar",
        "aprendizado.buscar",
        "aprendizado.relembrar",
        "revisao.hoje",
        "revisao.anotar",
        "revisao.semana",
        "revisao.historico",
        "treino.resumo",
        "busca.tudo",
        "sugestoes.listar",
        "plano.dia",
        "plano.estudos",
        "inicio.passos",
        "previsao.sobra",
        "entrada.listar",
        "entrada.abrir",
    }


def test_category_is_chosen_and_learned(dispatch: Dispatch) -> None:
    def add(text: str, **more: str) -> str:
        return data(dispatch("financas", "add", description=text, amount="10", **more)).category

    assert add("Uber") == "transporte"
    assert add("Presente da Ana") == "outros"
    assert add("Presente da Ana", category="família") == "família"
    assert add("presente da ana") == "família"
    assert add("Uber", category="outros") == "outros"  # o que a pessoa diz vale
    assert add("Uber", kind="income") == "outros"
