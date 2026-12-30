"""Casos que uma revisão quebrou: viradas de mês, correções e pedidos aprovados tarde."""

import base64
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from jarvis.assistant.llm import Message, ModelReply, Tool, ToolCall
from jarvis.assistant.progress import Stop
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.tasks.phrase import understand
from tests.conftest import Dispatch

type Run = Callable[..., Any]


def at(text: str) -> datetime:
    return datetime.fromisoformat(f"{text}:00-03:00").astimezone(UTC)


NOW = at("2026-12-26T14:00")  # um sábado
LOCAL = datetime(2026, 12, 26, 14, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
BAKERY = "2026-12-12,Padaria,10.00\n"


@pytest.fixture
def ok(dispatch: Dispatch) -> Run:
    def run(module: str, action: str, *, now: datetime = NOW, **args: Any) -> Any:
        response = dispatch(module, action, now=now, **args)
        assert response.ok, response.message
        return response

    return run


def bring(ok: Run, lines: str, due: str = "2027-01-06", **more: Any) -> Any:
    content = base64.b64encode(f"date,title,amount\n{lines}".encode()).decode()
    args = {"name": "x.csv", "content": content, "card": "Roxo", "due_date": due, **more}
    return ok("faturas", "importar", **args).data


def names(ok: Run, month: str = "2026-12") -> list[str]:
    return [i.description for i in ok("financas", "listar", month=month).data]


# Faturas


@pytest.mark.parametrize("title", ["Loja Azul", "Estorno Loja Azul", "Estorno de Loja Azul"])
def test_a_refund_leaves_and_returns_with_its_place(ok: Run, title: str) -> None:
    bring(ok, f"2026-12-10,Loja Azul,500.00\n2026-12-15,{title},-500.00\n{BAKERY}")
    out = ok("faturas", "classificar", merchant="lojaazul", category=None).data
    assert out.current.spent_cents == 1000
    back = ok("faturas", "classificar", merchant="lojaazul", category="roupas").data
    assert back.current.spent_cents == 1000
    assert all(c.total_cents >= 0 for c in back.current.categories)


def test_installments_of_someone_else_leave_the_forecast(ok: Run) -> None:
    ok("planejamento", "nova_conta", name="Salário", amount=1000, day=28, kind="income")
    bring(ok, f"2026-12-10,Loja Azul - Parcela 1/5,300.00\n{BAKERY}")
    data = ok("faturas", "classificar", merchant="lojaazul", category=None).data
    assert all(m.purchases_cents == 0 for m in data.upcoming)
    assert ok("previsao", "sobra").data.months[1].installments_cents == 0


def test_a_paid_statement_does_not_ask_to_be_paid_again(ok: Run) -> None:
    bring(ok, BAKERY, remind=True)
    ok("tarefas", "feito", id=ok("tarefas", "listar").data[0].id)
    bring(ok, f"{BAKERY}2026-12-20,Bar,30.00\n", remind=True)
    assert ok("tarefas", "listar").data == []


def test_an_old_installment_is_still_the_same_when_the_file_grows(ok: Run) -> None:
    lines = f"2026-08-05,Geladeira - Parcela 5/10,100.00\n{BAKERY}"
    bring(ok, lines)
    item = next(t for t in ok("financas", "listar").data if "Geladeira" in t.description)
    ok("financas", "editar", id=item.id, description="Geladeira da praia")
    bring(ok, f"{lines}2026-12-11,Bar,20.00\n")
    assert sorted(names(ok)) == ["Bar", "Geladeira da praia", "Padaria"]


def test_choosing_others_also_teaches(ok: Run) -> None:
    bring(ok, "2026-11-10,Uber Viagem,20.00\n", "2026-12-06")
    ok("faturas", "classificar", merchant="uberviagem", category="outros")
    data = bring(ok, "2026-12-10,Uber Viagem,25.00\n")
    assert data.current.categories[0].category == "outros"


# Contas e sugestões


def test_income_that_came_with_another_name_is_not_counted_twice(ok: Run) -> None:
    now = at("2026-12-28T11:00")
    ok("planejamento", "nova_conta", name="Salário", amount=3000, day=28, kind="income")
    ok("financas", "add", description="Pix Azul", amount=3000, kind="income", now=now)
    offers = ok("sugestoes", "listar", now=now).data
    assert [o.key.split(":")[0] for o in offers] == ["pay"]
    ok("sugestoes", "aceitar", key=offers[0].key, now=now)
    assert ok("financas", "resumo", month="2026-12", now=now).data.income_cents == 300000


def test_a_payment_with_another_name_is_offered_across_the_month(ok: Run) -> None:
    ok("planejamento", "nova_conta", name="Escola", amount=800, day=31)
    later = at("2027-01-01T11:00")
    ok("financas", "add", description="Colégio Sol", amount=800, date="2026-12-31", now=later)
    offer = ok("sugestoes", "listar", now=later).data[-1]
    assert offer.key.startswith("pay:")
    ok("sugestoes", "aceitar", key=offer.key, now=later)
    december = ok("planejamento", "panorama", month="2026-12", now=later).data
    assert december.bills[0].paid_cents == 80000
    ok("sugestoes", "desfazer", key=offer.key, now=later)
    december = ok("planejamento", "panorama", month="2026-12", now=later).data
    assert december.bills[0].paid_cents is None


def test_paying_early_goes_to_the_next_month(ok: Run) -> None:
    begin, now = at("2026-12-01T10:00"), at("2026-12-30T10:00")
    ok("planejamento", "nova_conta", name="Aluguel", amount=1000, day=5, now=begin)
    ok("planejamento", "pagar_conta", bill="Aluguel", now=at("2026-12-05T10:00"))
    ok("planejamento", "pagar_conta", bill="Aluguel", now=now)
    january = ok("planejamento", "panorama", month="2027-01", now=now).data
    assert january.bills[0].paid_cents == 100000


def test_saying_twice_that_it_was_paid_does_not_pay_the_next_month(
    ok: Run, dispatch: Dispatch
) -> None:
    now = at("2026-12-05T10:00")
    ok("planejamento", "nova_conta", name="Aluguel", amount=1000, day=5, now=now)
    ok("planejamento", "pagar_conta", bill="Aluguel", now=now)
    assert not dispatch("planejamento", "pagar_conta", bill="Aluguel", now=now).ok


def test_a_payment_dated_in_december_pays_december(ok: Run) -> None:
    now = at("2027-01-14T10:00")
    ok("planejamento", "nova_conta", name="Luz", amount=100, day=28)
    ok("planejamento", "pagar_conta", bill="Luz", date="2026-12-28", now=now)
    paid = [
        ok("planejamento", "panorama", month=month, now=now).data.bills[0].paid_cents
        for month in ("2026-12", "2027-01")
    ]
    assert paid == [10000, None]


def test_an_ended_bill_can_come_back_already_paid(ok: Run) -> None:
    bill = {"name": "Internet", "amount": 100, "day": 28}
    ok("planejamento", "nova_conta", **bill)
    ok("planejamento", "pagar_conta", bill="Internet")
    ok("planejamento", "encerrar_conta", bill="Internet")
    ok("planejamento", "nova_conta", **bill)
    assert [b.paid_cents for b in ok("planejamento", "panorama").data.bills] == [10000]


def test_an_ended_bill_is_not_suggested(ok: Run) -> None:
    for month in ("2026-10", "2026-11", "2026-12"):
        ok("financas", "add", description="Academia Forte", amount=100, date=f"{month}-10")
    assert len(ok("sugestoes", "listar").data) == 1
    ok("planejamento", "nova_conta", name="Academia Forte", amount=100, day=10)
    ok("planejamento", "encerrar_conta", bill="Academia Forte")
    assert ok("sugestoes", "listar").data == []


def test_undoing_the_reserve_brings_back_its_day(ok: Run, dispatch: Dispatch) -> None:
    ok("planejamento", "atualizar_liberdade", reserve=1000, now=at("2026-11-01T10:00"))
    cdb = {"name": "CDB", "kind": "cdi", "rate": 100, "balance": 2000}
    ok("investimentos", "novo", **cdb, now=at("2026-12-20T10:00"))
    ok("sugestoes", "aceitar", key="reserve")
    ok("sugestoes", "desfazer", key="reserve")
    freedom = ok("planejamento", "panorama").data.freedom
    assert (freedom.reserve_cents, freedom.reserve_date) == (100000, date(2026, 11, 1))
    assert not dispatch("planejamento", "desfazer_reserva", date="2026-10-01").ok


def test_undoing_late_tasks_keeps_what_the_person_changed(ok: Run) -> None:
    for title in "ABC":
        ok("tarefas", "add", title=title, due_date="2026-12-20")
    ok("sugestoes", "aceitar", key="late")
    ok("tarefas", "editar", id=1, due_date="2027-01-10")
    ok("sugestoes", "desfazer", key="late")
    due = {t.title: t.due_date for t in ok("tarefas", "listar").data}
    assert due == {"A": date(2027, 1, 10), "B": date(2026, 12, 20), "C": date(2026, 12, 20)}


# Investimentos


@pytest.mark.parametrize(("before", "after"), [(5, 28), (28, 5)])
def test_a_new_day_neither_repeats_nor_skips_the_contribution(
    ok: Run, before: int, after: int
) -> None:
    begin = at("2026-11-01T10:00")
    ok("investimentos", "novo", name="Futuro", kind="pension", balance=1000, now=begin)
    ok("investimentos", "aporte_automatico", id=1, own=500, day=before, now=begin)
    ok("investimentos", "aporte_automatico", id=1, own=500, day=after)
    data = ok("investimentos", "resumo", now=at("2026-12-31T10:00")).data
    assert data.own_cents == 200000  # 1.000 do começo, novembro e dezembro


def test_a_good_month_is_not_a_promise(ok: Run) -> None:
    begin = at("2026-12-01T10:00")
    ok("investimentos", "definir_cdi", rate=13.65, now=begin)
    ok("investimentos", "novo", name="Ações", kind="other", balance=10000, now=begin)
    now = at("2026-12-18T10:00")
    ok("investimentos", "atualizar", investment="Ações", balance=11000, now=now)
    data = ok("investimentos", "resumo").data
    assert data.projections[-1].total_cents == data.total_cents


# Rotina e tarefas


def _routine(ok: Run) -> None:
    ok("rotina", "salvar_habito", name="Estudo", unit="minutes")
    for mode_id, name, target in ((1, "Normal", 60), (2, "Aula", 30), (5, "Folga", 60)):
        items = [{"habit_id": 1, "target": target, "min_target": 20}]
        ok("rotina", "salvar_modo", id=mode_id, name=name, items=items)


def test_a_class_added_later_changes_the_goal_of_the_day(ok: Run) -> None:
    _routine(ok)
    ok("rotina", "ligar_agenda", title="Cálculo", mode_id=2)
    ok("rotina", "registrar", habit="Estudo", amount=30)
    ok("agenda", "criar", title="Cálculo", date="2026-12-26", start_time="19:00")
    item = ok("rotina", "dia").data.items[0]
    assert (item.target, item.level) == (30, "full")
    ok("agenda", "remover", id=1)
    item = ok("rotina", "dia").data.items[0]
    assert (item.target, item.level) == (60, "kept")


def test_a_habit_whose_time_has_passed_gets_another_place(ok: Run) -> None:
    ok("rotina", "salvar_habito", name="Estudo", unit="minutes")
    morning = {"habit_id": 1, "target": 60, "start_time": "09:00", "end_time": "10:00"}
    ok("rotina", "salvar_modo", id=5, name="Folga", items=[morning])
    (slot,) = ok("plano", "dia").data.slots
    assert slot.title == "Estudo" and slot.start >= "14:00"


@pytest.mark.parametrize(
    ("text", "day", "time", "repeat"),
    [
        ("reunião amanhã às 10:30h", "2026-12-27", "10:30", None),
        ("reunião amanhã às 10h30min", "2026-12-27", "10:30", None),
        ("consulta segunda às 14hs", "2026-12-28", "14:00", None),
        ("consulta dia 3 de fev às 9h", "2027-02-03", "09:00", None),
        ("remédio de segunda a sexta às 9h", None, "09:00", "todo dia útil"),
        ("prova dia 15-03", "2027-03-15", None, None),
        ("pagar parcela 3/12 do sofá", None, None, None),
        ("revisão do carro daqui a duas semanas", "2027-01-09", None, None),
        ("ligar daqui a 3 dias", "2026-12-29", None, None),
        ("pagar o aluguel dia primeiro", "2027-01-01", None, None),
        ("desligar o forno hoje à meia-noite e meia", "2026-12-27", "00:30", None),
    ],
)
def test_phrases(text: str, day: str | None, time: str | None, repeat: str | None) -> None:
    found = understand(text, LOCAL)
    due = found.due_date.isoformat() if found.due_date else None
    assert (due, found.due_time, found.repeat) == (day, time, repeat)


@pytest.mark.parametrize(
    ("repeat", "due", "moved", "following"),
    [
        ("todo dia 5", "2027-01-05", "2027-01-03", date(2027, 2, 5)),
        ("toda segunda", "2026-12-28", "2026-12-26", date(2027, 1, 4)),
    ],
)
def test_doing_it_early_does_not_repeat_it(
    ok: Run, repeat: str, due: str, moved: str, following: date
) -> None:
    ok("tarefas", "add", title="Relatório", repeat=repeat, due_date=due)
    ok("tarefas", "editar", id=1, due_date=moved)
    ok("tarefas", "feito", id=1, now=at(f"{moved}T10:00"))
    assert [t.due_date for t in ok("tarefas", "listar").data] == [following]


# Pedidos aprovados depois


class _Model:
    def __init__(self, tool: str, args: dict[str, Any]) -> None:
        self._replies = [ModelReply("", [ToolCall(tool, args)]), ModelReply("Confira o cartão.")]

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        return self._replies.pop(0)

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        raise NotImplementedError


type Ask = Callable[..., None]


@pytest.fixture
def late(registry: ModuleRegistry, db: Database, settings: Settings) -> Ask:
    """Pede num momento, faz algo no meio e aprova em outro."""

    def run(
        tool: str,
        args: dict[str, Any],
        asked: datetime,
        approved: datetime,
        between: Callable[[], object] = lambda: None,
    ) -> None:
        ConversationStore.init(db)
        assistant = Assistant(registry, _Model(tool, args))
        turn = assistant.ask(Context.create(db, settings.zone, asked), "faz isso")
        between()
        assistant.decide(
            Context.create(db, settings.zone, approved), turn.proposals[0].id, approve=True
        )

    return run


def test_an_expense_keeps_the_day_it_was_told(ok: Run, late: Ask) -> None:
    args = {"description": "Mercado", "amount": 87}
    late("financas_add", args, at("2026-12-31T23:50"), at("2027-01-01T09:00"))
    assert (names(ok, "2026-12"), names(ok, "2027-01")) == (["Mercado"], [])


def test_the_bill_on_the_card_is_the_one_that_ends(ok: Run, late: Ask, dispatch: Dispatch) -> None:
    ok("planejamento", "nova_conta", name="Luz", amount=100, day=28)
    ok("planejamento", "nova_conta", name="Luz da praia", amount=50, day=28)

    def meanwhile() -> None:
        ok("planejamento", "encerrar_conta", bill="1")

    late("planejamento_encerrar_conta", {"bill": "luz"}, NOW, NOW, meanwhile)
    assert [b.name for b in ok("planejamento", "panorama").data.bills] == ["Luz da praia"]
