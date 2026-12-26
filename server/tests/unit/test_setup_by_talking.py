"""Cadastrar a vida conversando: contas, salário, previdência, aulas e limites."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import BaseModel

from jarvis.assistant.guards import mistake_in
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.agenda.models import AbsenceArgs
from jarvis.modules.planning.models import BudgetArgs, FreedomArgs, NewBillArgs
from jarvis.modules.routine.models import RemindArgs
from tests.conftest import Dispatch

FRIDAY = datetime(2026, 12, 25, 19, tzinfo=UTC)
BILL = NewBillArgs.model_validate({"name": "Academia", "amount": 110, "day": 1})


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, **args: Any) -> Any:
        response = dispatch(module, action, now=FRIDAY, **args)
        assert response.ok, response.message
        return response

    return run


def test_a_salary_that_changed(ok: Any, dispatch: Dispatch) -> None:
    ok("planejamento", "nova_conta", name="Salário", amount=5200, day=5, kind="income")
    changed = ok("planejamento", "mudar_conta", bill="salario", amount=6500)
    assert changed.message == "Salário: R$ 6.500,00, todo dia 5."
    [bill] = ok("planejamento", "panorama", month="2027-01").data.bills
    assert (bill.name, bill.kind, bill.amount_cents, bill.day) == ("Salário", "income", 650000, 5)
    assert ok("planejamento", "mudar_conta", bill="Salário", day=7).message.endswith("todo dia 7.")
    assert not dispatch("planejamento", "mudar_conta", now=FRIDAY, bill="Salário").ok
    assert not dispatch("planejamento", "mudar_conta", now=FRIDAY, bill="Nada", amount=1).ok


def test_what_goes_in_every_month(ok: Any) -> None:
    ok("investimentos", "novo", name="Previdência", kind="pension", balance=12000)
    done = ok("investimentos", "aporte_mensal", investment="previ", own=300, company=300, day=5)
    assert "R$ 300,00 mais R$ 300,00 da empresa, todo dia 5" in done.message


def test_a_class_says_until_when(ok: Any) -> None:
    created = ok(
        "agenda", "criar", title="Cálculo", date="2026-12-28", weekly=True, until="2027-07-10"
    )
    assert "toda semana até 10/07/2027" in created.message


def test_a_limit_is_for_a_category(
    db: Database, settings: Settings, registry: ModuleRegistry
) -> None:
    ctx = Context.create(db, settings.zone, FRIDAY)
    planning = registry.get("planejamento")
    assert planning
    with pytest.raises(JarvisError, match="categoria alimentação"):
        planning.describe_target(ctx, BudgetArgs.model_validate({"category": "ifood", "limit": 9}))
    lazer = BudgetArgs.model_validate({"category": "Lazer", "limit": 300})
    assert planning.describe_target(ctx, lazer) == "lazer: sem limite"


@pytest.mark.parametrize(
    ("args", "said", "wrong"),
    [
        (BILL, "meu plano de academia é 110 por mês", True),
        (BILL, "academia 110 todo dia 1", False),
        (BILL, "academia 110, dia primeiro", False),
        (AbsenceArgs(title="Inglês"), "faltei na aula de hoje", True),
        (AbsenceArgs(title="Inglês", date=date(2026, 12, 21)), "faltei na aula de hoje", True),
        (AbsenceArgs(title="Inglês", date=date(2026, 12, 21)), "faltei segunda", False),
        (AbsenceArgs(title="Inglês"), "faltei no inglês", False),
        (RemindArgs(habit="Leitura"), "quero ler 20 páginas por dia", True),
        (RemindArgs(habit="Leitura"), "para de me lembrar de ler", False),
    ],
)
def test_nothing_is_filled_in_by_guess(args: BaseModel, said: str, wrong: bool) -> None:
    assert (mistake_in(args, FRIDAY, said) is not None) is wrong


def test_an_empty_change_is_not_a_card(
    db: Database, settings: Settings, registry: ModuleRegistry
) -> None:
    planning = registry.get("planejamento")
    assert planning
    with pytest.raises(JarvisError, match="Diga quanto"):
        planning.describe_target(Context.create(db, settings.zone, FRIDAY), FreedomArgs())


def test_the_day_may_have_been_said_before() -> None:
    assert mistake_in(BILL, FRIDAY, "academia, 110", ["vence dia 1"]) is None
