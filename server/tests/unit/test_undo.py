"""Desfazer o que o Jarvis fez sozinho: um toque, um dia de prazo, nada além do que ele fez."""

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
    with pytest.raises(JarvisError, match="já foi desfeito"):
        assistant(registry).undo(ctx, turn.id, 0)

    turn = done(registry, ctx, "comprar leite", ("tarefas_add", {"title": "Comprar leite"}))
    later = Context.create(ctx.db, ctx.tz, FIXED_NOW + timedelta(hours=25))
    with pytest.raises(JarvisError, match="passou do prazo"):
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
    ok("rotina", "registrar", habit="Leitura", amount=1)
    with pytest.raises(JarvisError, match="mudou depois"):
        assistant(registry).undo(ctx, turn.id, 0)
    ok("rotina", "corrigir", habit="Leitura", amount=15)
    back(registry, ctx, turn)  # o erro não gastou o botão
    assert pages() == 5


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
        ("investimentos_atualizar", {"investment": "CDB Azul", "balance": 1000}),
    )
    assert [a.ok for a in turn.actions] == [True] * 3, turn.actions
    # O saldo novo tomou o lugar do de antes, no mesmo dia: não há como voltar.
    assert [a.undo for a in turn.actions] == [UndoState.ready, UndoState.ready, None]
    back(registry, ctx, turn, 1)
    back(registry, ctx, turn, 0)
    assert ok("investimentos", "resumo").investments == []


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
