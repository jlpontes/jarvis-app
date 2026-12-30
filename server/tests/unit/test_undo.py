"""Desfazer o que o Jarvis fez sozinho: um toque, um dia de prazo, nada além do que ele fez."""

from base64 import b64encode
from datetime import timedelta
from typing import Any

import pytest

from jarvis.assistant.guards import asks_undo
from jarvis.assistant.models import Turn, UndoState
from jarvis.assistant.service import SPOKEN_UNDO
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, Dispatch
from tests.unit.test_assistant import assistant, say, use


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


@pytest.fixture
def ok(dispatch: Dispatch) -> Any:
    def run(module: str, action: str, **args: Any) -> Any:
        response = dispatch(module, action, **args)
        assert response.ok, response.message
        return response.data

    return run


def done(registry: ModuleRegistry, ctx: Context, text: str, *calls: Any) -> Turn:
    return assistant(registry, use(*calls), say("Pronto.")).ask(ctx, text)


def back(registry: ModuleRegistry, ctx: Context, turn: Turn, position: int = 0) -> str:
    message, after = assistant(registry).undo(ctx, turn.id, position)
    assert after.actions[position].undo is UndoState.done
    return message


def refused(registry: ModuleRegistry, ctx: Context, turn: Turn, why: str) -> None:
    """Não desfaz, explica, e o botão some."""
    with pytest.raises(JarvisError, match=why):
        assistant(registry).undo(ctx, turn.id, 0)
    (seen,) = [t for t in assistant(registry).history(ctx) if t.id == turn.id]
    assert seen.actions[0].undo is None


def test_each_creation_can_be_taken_back(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    turn = done(
        registry,
        ctx,
        "gastei 32 no almoço, comprar pão, aprendi SQL, a vaga é a 37 e dentista dia 30/11/2026",
        ("financas_add", {"kind": "expense", "amount": 32, "description": "Almoço"}),
        ("tarefas_add", {"title": "Comprar pão"}),
        ("aprendizado_anotar", {"title": "SQL"}),
        ("memoria_guardar", {"text": "A minha vaga é a 37"}),
        ("agenda_criar", {"title": "Dentista", "date": "2026-11-30"}),
    )
    assert [a.undo for a in turn.actions] == [UndoState.ready] * 5
    for position in range(5):
        assert back(registry, ctx, turn, position).startswith("Desfeito. ")
    assert ok("financas", "listar") == ok("tarefas", "listar") == ok("memoria", "listar") == []
    assert ok("aprendizado", "buscar").notes == []
    assert ok("agenda", "ver", start="2026-11-30").events == []


def test_only_once_and_only_for_a_day(ctx: Context, registry: ModuleRegistry) -> None:
    turn = done(registry, ctx, "comprar pão", ("tarefas_add", {"title": "Comprar pão"}))
    back(registry, ctx, turn)
    with pytest.raises(JarvisError, match="não dá mais"):
        assistant(registry).undo(ctx, turn.id, 0)

    turn = done(registry, ctx, "comprar leite", ("tarefas_add", {"title": "Comprar leite"}))
    later = Context.create(ctx.db, ctx.tz, FIXED_NOW + timedelta(hours=25))
    with pytest.raises(JarvisError, match="não dá mais"):
        assistant(registry).undo(later, turn.id, 0)
    assert assistant(registry).history(later)[-1].actions[0].undo is None


def test_what_only_looked_has_nothing_to_undo(ctx: Context, registry: ModuleRegistry) -> None:
    turn = done(registry, ctx, "o que tenho?", ("tarefas_listar", {}))
    assert (turn.actions[0].reads, turn.actions[0].undo) == (True, None)


def test_a_habit_goes_back_to_what_it_was(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    ok("rotina", "salvar_habito", name="Leitura", unit="pages")
    ok("rotina", "registrar", habit="Leitura", amount=5)
    turn = done(
        registry, ctx, "li 10 páginas", ("rotina_registrar", {"habit": "Leitura", "amount": 10})
    )

    def pages() -> int:
        return next(i.amount for i in ok("rotina", "dia").items if i.title == "Leitura")

    assert pages() == 15
    back(registry, ctx, turn)
    assert pages() == 5
    call = ("rotina_registrar", {"habit": "Leitura", "amount": 10})
    turn = done(registry, ctx, "li 10 páginas", call)
    ok("rotina", "registrar", habit="Leitura", amount=1)
    refused(registry, ctx, turn, "mudou depois")
    assert pages() == 16


def test_the_mode_goes_back(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    before = ok("rotina", "dia")
    first = done(registry, ctx, "dia caótico", ("rotina_modo", {"mode": "Caótico"}))
    second = done(registry, ctx, "modo viagem", ("rotina_modo", {"mode": "Viagem"}))
    back(registry, ctx, second)
    assert ok("rotina", "dia").mode_name == "Caótico"
    back(registry, ctx, first)
    now = ok("rotina", "dia")
    assert (now.mode_name, now.mode_source) == (before.mode_name, before.mode_source)


def test_a_paid_bill_reopens(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    day = FIXED_NOW.day
    turn = done(
        registry,
        ctx,
        f"internet é 100 todo dia {day}",
        ("planejamento_nova_conta", {"name": "Internet", "amount": 100, "day": day}),
    )
    paid = done(
        registry, ctx, "paguei a internet", ("planejamento_pagar_conta", {"bill": "Internet"})
    )
    assert len(ok("financas", "listar")) == 1
    back(registry, ctx, paid)
    assert ok("financas", "listar") == []
    back(registry, ctx, turn)
    assert ok("planejamento", "panorama").bills == []


def test_investments(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    turn = done(
        registry,
        ctx,
        "tenho 1000 num CDB de 100% do CDI",
        ("investimentos_novo", {"name": "CDB Azul", "kind": "cdi", "rate": 100, "balance": 1000}),
        ("investimentos_movimentar", {"investment": "CDB Azul", "amount": 1000}),
    )
    assert [a.undo for a in turn.actions] == [UndoState.ready] * 2, turn.actions
    back(registry, ctx, turn, 1)
    back(registry, ctx, turn, 0)
    assert ok("investimentos", "resumo").investments == []


def test_a_replaced_balance_has_no_way_back(
    ctx: Context, registry: ModuleRegistry, ok: Any
) -> None:
    ok("investimentos", "novo", name="CDB Azul", kind="cdi", rate=100, balance=900)
    call = ("investimentos_atualizar", {"investment": "CDB Azul", "balance": 1000})
    turn = done(registry, ctx, "o CDB está com 1000", call)
    assert (turn.actions[0].ok, turn.actions[0].undo) == (True, None)


def test_what_was_already_there_is_not_erased(
    ctx: Context, registry: ModuleRegistry, ok: Any
) -> None:
    ok("memoria", "guardar", text="A minha vaga é a 37")
    call = ("memoria_guardar", {"text": "a minha vaga é a 37"})
    turn = done(registry, ctx, "a minha vaga é a 37", call)
    assert turn.actions[0].undo is None


def test_typing_undo_takes_back_the_last_answer(
    ctx: Context, registry: ModuleRegistry, ok: Any
) -> None:
    two = [("tarefas_add", {"title": title}) for title in ("Comprar pão", "Comprar leite")]
    done(registry, ctx, "comprar pão e comprar leite", *two)
    assert assistant(registry).ask(ctx, "Desfaz.", spoken=True).reply == SPOKEN_UNDO
    assert len(ok("tarefas", "listar")) == 2


def test_typed_right_after(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    two = [("tarefas_add", {"title": title}) for title in ("Comprar pão", "Comprar leite")]
    done(registry, ctx, "comprar pão e comprar leite", *two)
    assert assistant(registry).ask(ctx, "Desfaz isso!").reply.count("Desfeito.") == 2
    assert ok("tarefas", "listar") == []
    # Na próxima pergunta, a IA sabe que aquilo não vale mais.
    jarvis = assistant(registry, say("Nada em aberto."))
    jarvis.ask(ctx, "e agora?")
    sent: Any = jarvis._model  # pyright: ignore[reportPrivateUsage]
    told = [m["content"] for m in sent.requests[0] if m["role"] == "tool"]
    assert len(told) == 2 and all("a pessoa desfez" in text for text in told)
    assert not any("position" in m for m in sent.requests[0])


def test_only_a_plain_request_counts() -> None:
    assert asks_undo("Desfaz isso.") and asks_undo("desfazer")
    assert not asks_undo("desfaz a consulta de terça") and not asks_undo("desfaz a mala")


def test_an_absence_is_taken_back(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    day = ctx.today - timedelta(days=7)
    ok("agenda", "criar", title="Cálculo", date=day.isoformat(), start_time="19:00", weekly=True)
    call = ("agenda_faltar", {"title": "Cálculo", "date": day.isoformat()})
    turn = done(registry, ctx, f"faltei em cálculo dia {day:%d/%m/%Y}", call)
    assert [a.ok for a in turn.actions] == [True], turn.actions
    back(registry, ctx, turn)
    assert [a.missed for a in ok("agenda", "faltas") if a.missed] == []


# O que a revisão achou


def test_what_a_statement_confirmed_stays(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    call = ("financas_add", {"kind": "expense", "amount": 32, "description": "Almoço"})
    turn = done(registry, ctx, "gastei 32 no almoço", call)
    text = f"Data;Histórico;Valor;Saldo\n{ctx.today:%d/%m/%Y};PIX QRS ALMOCO;-32,00;1\n"
    content = b64encode(text.encode()).decode()
    ok("extrato", "importar", name="x.csv", content=content, account="B")
    refused(registry, ctx, turn, "mudou depois")
    assert len(ok("financas", "listar")) == 1


def test_what_the_person_changed_stays(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    turn = done(registry, ctx, "comprar pão", ("tarefas_add", {"title": "Comprar pão"}))
    ok("tarefas", "editar", id=1, title="Levar o carro na revisão")
    refused(registry, ctx, turn, "mudou depois")

    call = ("tarefas_add", {"title": "Regar as plantas", "repeat": "todo dia"})
    turn = done(registry, ctx, "regar as plantas todo dia", call)
    ok("tarefas", "feito", id=2)
    refused(registry, ctx, turn, "mudou depois")

    call = ("financas_add", {"kind": "expense", "amount": 32, "description": "Almoço"})
    turn = done(registry, ctx, "gastei 32 no almoço", call)
    ok("financas", "remover", id=1)
    refused(registry, ctx, turn, "não está mais lá")


def test_a_later_mode_stays(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    turn = done(registry, ctx, "dia caótico", ("rotina_modo", {"mode": "Caótico"}))
    ok("rotina", "modo", mode="Viagem")
    refused(registry, ctx, turn, "mudou depois")
    assert ok("rotina", "dia").mode_name == "Viagem"


def test_another_payment_stays(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    ok("planejamento", "nova_conta", name="Internet", amount=100, day=FIXED_NOW.day)
    call = ("planejamento_pagar_conta", {"bill": "Internet"})
    turn = done(registry, ctx, "paguei a internet", call)
    ok("planejamento", "desfazer_pagamento", bill="Internet")
    ok("planejamento", "pagar_conta", bill="Internet", amount=112.5)
    refused(registry, ctx, turn, "mudou depois")
    assert [t.amount_cents for t in ok("financas", "listar")] == [11250]


def test_a_paid_bill_is_not_erased(dispatch: Dispatch) -> None:
    dispatch("planejamento", "nova_conta", name="Internet", amount=100, day=FIXED_NOW.day)
    dispatch("planejamento", "pagar_conta", bill="Internet")
    assert "já teve pagamento" in dispatch("planejamento", "apagar_conta", bill="Internet").message


def test_typing_after_saying_it(ctx: Context, registry: ModuleRegistry, ok: Any) -> None:
    done(registry, ctx, "comprar pão", ("tarefas_add", {"title": "Comprar pão"}))
    assistant(registry).ask(ctx, "desfaz", spoken=True)
    assert assistant(registry).ask(ctx, "desfaz").reply.startswith("Desfeito.")
    assert ok("tarefas", "listar") == []


@pytest.mark.parametrize("stops", [True, False])
def test_clearing_the_conversation_meanwhile(
    ctx: Context, registry: ModuleRegistry, ok: Any, stops: bool
) -> None:
    """Apagar pela tela também para a resposta. Sem o pedido de parar, o que foi feito fica."""
    calls = [("tarefas_add", {"title": title}) for title in ("Comprar pão", "Comprar leite")]
    jarvis = assistant(registry, use(*calls), say("Pronto."))
    model: Any = jarvis._model  # pyright: ignore[reportPrivateUsage]
    chat = model.chat

    def cleared(messages: Any, tools: Any, stop: Any) -> Any:
        jarvis.clear(ctx) if stops else ConversationStore(ctx.db).clear()
        return chat(messages, tools)

    model.chat = cleared
    with pytest.raises(JarvisError, match="apagada"):
        jarvis.ask(ctx, "comprar pão e comprar leite")
    assert len(ok("tarefas", "listar")) == (0 if stops else 2)
