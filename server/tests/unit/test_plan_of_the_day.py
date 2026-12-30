"""Marcar o plano do dia com um ok só, responder a vários cartões de uma vez, e desfazer.

FIXED_NOW é terça-feira, 17/11/2026, 12:00.
"""

from datetime import timedelta
from typing import Any

import pytest

from jarvis.assistant.guards import answer_to_all, invented_plan
from jarvis.assistant.llm import ModelReply, ToolCall
from jarvis.assistant.models import ProposalStatus, Turn, UndoState
from jarvis.assistant.service import NO_PLAN, SPOKEN_YES, Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, Dispatch
from tests.unit.test_assistant import FakeModel, say, use
from tests.unit.test_dayplan import habit, ok, plan, routine

TODAY = "2026-11-17"


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


@pytest.fixture
def day(dispatch: Dispatch) -> Dispatch:
    """Uma tarefa atrasada, uma de hoje e um hábito, todos sem hora."""
    study = habit(dispatch, "Estudo")
    routine(dispatch, {"habit_id": study, "target": 60})
    ok(dispatch, "tarefas", "add", title="Pagar boleto", due_date="2026-11-10")
    ok(dispatch, "tarefas", "add", title="Remédio", due_date=TODAY)
    return dispatch


def organize(ctx: Context, registry: ModuleRegistry, *more: ModelReply) -> tuple[Assistant, Turn]:
    jarvis = Assistant(registry, FakeModel(use(("plano_dia", {})), say("Dá para encaixar."), *more))
    return jarvis, jarvis.ask(ctx, "organiza meu dia")


def tasks(dispatch: Dispatch) -> dict[str, tuple[str, str | None]]:
    found = ok(dispatch, "tarefas", "listar").data
    return {t.title: (str(t.due_date), t.due_time) for t in found}


def test_the_plan_comes_with_a_card_and_changes_nothing(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    before = tasks(day)
    _, turn = organize(ctx, registry)
    assert turn.reply == "Dá para encaixar."  # não fala em ok: a pessoa não pediu para marcar
    [card] = turn.proposals
    assert (card.title, card.target) == ("Marcar este plano", "Hoje")
    assert card.changes == [
        "12:00 às 13:00 Estudo: na agenda",
        "13:10 Pagar boleto: aviso na hora",
        "13:50 Remédio: aviso na hora",
    ]
    assert tasks(day) == before


def test_one_ok_marks_everything_and_one_undo_brings_it_back(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    before = tasks(day)
    jarvis, turn = organize(ctx, registry, say("Às ordens."))
    marked = jarvis.decide(ctx, turn.proposals[0].id, True)
    assert marked.proposals[0].status is ProposalStatus.done
    assert {when for when, _ in tasks(day).values()} == {TODAY}
    assert all(hour for _, hour in tasks(day).values())
    [event] = ok(day, "agenda", "ver", days=1).data.events
    assert event.title == "Estudo"
    assert not any(proposed for *_, proposed in plan(day))  # nada mais a encaixar

    position = marked.proposals[0].position
    assert position == 1 and marked.actions[position].undo is UndoState.ready
    message, back = jarvis.undo(ctx, turn.id, position)
    assert "voltou a ser como era" in message and back.actions[position].undo is UndoState.done
    assert tasks(day) == before
    assert ok(day, "agenda", "ver", days=1).data.events == []

    # A IA fica sabendo que foi marcado e depois desfeito.
    jarvis.ask(ctx, "oi")
    model: Any = jarvis._model  # pyright: ignore[reportPrivateUsage]
    told = [str(m["content"]) for m in model.requests[-1]]
    assert not any("já foi feito.)" in text for text in told)


def test_yes_and_then_undo_by_writing(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    before = tasks(day)
    jarvis, _ = organize(ctx, registry)
    assert jarvis.ask(ctx, "sim", spoken=True).reply == SPOKEN_YES
    assert tasks(day) == before
    jarvis, _ = organize(ctx, registry)
    assert jarvis.ask(ctx, "pode").reply.startswith("Marcado: ")
    assert "Desfeito" in jarvis.ask(ctx, "desfaz").reply
    assert tasks(day) == before


def test_a_new_plan_replaces_the_old_card(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    jarvis, first = organize(ctx, registry)
    organize(ctx, registry)
    assert jarvis.history(ctx)[0].id == first.id
    assert jarvis.history(ctx)[0].proposals[0].status is ProposalStatus.replaced


def test_what_changed_since_the_plan_is_left_alone(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    jarvis, turn = organize(ctx, registry)
    ok(day, "tarefas", "feito", id=2)
    ok(day, "tarefas", "editar", id=1, due_date=TODAY, due_time="21:00")
    marked = jarvis.decide(ctx, turn.proposals[0].id, True)
    result = marked.proposals[0].result or ""
    assert "Estudo" in result and "Ficou de fora" in result
    assert tasks(day)["Pagar boleto"] == (TODAY, "21:00")


def test_a_plan_whose_hours_passed(ctx: Context, registry: ModuleRegistry, day: Dispatch) -> None:
    before = tasks(day)
    jarvis, turn = organize(ctx, registry)
    late = Context.create(ctx.db, ctx.tz, FIXED_NOW + timedelta(hours=10))
    marked = jarvis.decide(late, turn.proposals[0].id, True)
    assert (marked.proposals[0].result or "").startswith("Nada para marcar.")
    assert marked.proposals[0].position is None  # nada feito, nada a desfazer
    assert tasks(day) == before


def test_an_empty_day_has_no_card(ctx: Context, registry: ModuleRegistry) -> None:
    assert organize(ctx, registry)[1].proposals == []


def test_marking_is_all_or_nothing(day: Dispatch, dispatch: Dispatch) -> None:
    before = tasks(day)
    slots = [
        {"kind": "task", "id": 1, "title": "Pagar boleto", "start": "14:00", "end": "14:30"},
        {"kind": "habit", "id": 1, "title": "Estudo", "start": "16:00", "end": "15:00"},
    ]
    assert not dispatch("plano", "marcar", date=TODAY, slots=slots).ok
    assert tasks(day) == before
    assert not dispatch("plano", "marcar", date="2026-11-16", slots=slots[:1]).ok


# --- Vários cartões ---


def two_cards(ctx: Context, registry: ModuleRegistry, dispatch: Dispatch) -> tuple[Assistant, Turn]:
    for title in ("Comprar pão", "Comprar leite"):
        ok(dispatch, "tarefas", "add", title=title)
    calls = [ToolCall("tarefas_remover", {"id": i}) for i in (1, 2)]
    jarvis = Assistant(registry, FakeModel(ModelReply("", calls), say("Confirma?")))
    return jarvis, jarvis.ask(ctx, "apaga o pão e o leite")


@pytest.mark.parametrize("approve", [True, False])
def test_answering_all_cards_at_once(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, approve: bool
) -> None:
    jarvis, turn = two_cards(ctx, registry, dispatch)
    answered = jarvis.decide_all(ctx, turn.id, approve)
    expected = ProposalStatus.done if approve else ProposalStatus.rejected
    assert [p.status for p in answered.proposals] == [expected] * 2
    assert len(tasks(dispatch)) == (0 if approve else 2)
    with pytest.raises(JarvisError, match="já foram respondidos"):
        jarvis.decide_all(ctx, turn.id, approve)


def test_one_that_fails_does_not_stop_the_others(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    jarvis, turn = two_cards(ctx, registry, dispatch)
    ok(dispatch, "tarefas", "remover", id=1)
    answered = jarvis.decide_all(ctx, turn.id, True)
    assert [p.status for p in answered.proposals] == [ProposalStatus.failed, ProposalStatus.done]
    assert tasks(dispatch) == {}


def test_approve_all_by_writing_never_by_voice(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    jarvis, _ = two_cards(ctx, registry, dispatch)
    assert jarvis.ask(ctx, "aprova tudo", spoken=True).reply == SPOKEN_YES
    assert len(tasks(dispatch)) == 2


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Aprova tudo!", True),
        ("sim, para todos", True),
        ("pode, os dois", True),
        ("recusa tudo", False),
        ("não para todos", False),
        ("sim", None),
        ("apaga tudo", None),
        ("aprova tudo menos o pão", None),
        ("tudo", None),
    ],
)
def test_what_counts_as_all(text: str, answer: bool | None) -> None:
    assert answer_to_all(text) is answer


def test_an_approved_creation_can_be_undone_too(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    """O cartão que nasce de uma dúvida cria algo: tem o mesmo Desfazer do que ele cria sozinho."""
    lunch = {"description": "almoço", "amount": 4000}
    jarvis = Assistant(registry, FakeModel(use(("financas_add", lunch)), say("Confirma?")))
    turn = jarvis.ask(ctx, "gastei 40 no almoço")
    assert turn.actions == []  # 4.000 não é o que ela disse: virou cartão
    done = jarvis.decide(ctx, turn.proposals[0].id, True)
    assert len(ok(dispatch, "financas", "listar").data) == 1
    jarvis.undo(ctx, turn.id, done.proposals[0].position or 0)
    assert ok(dispatch, "financas", "listar").data == []


INVENTED = "10:00 - Estudo\n11:30 - Academia\n14:00 - Leitura"


def test_hours_that_came_from_nowhere_are_sent_back(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    model = FakeModel(say(INVENTED), use(("plano_dia", {})), say("Estudo às 12:00, boleto 13:10."))
    turn = Assistant(registry, model).ask(ctx, "organiza meu dia")
    assert turn.reply == "Estudo às 12:00, boleto 13:10." and len(turn.proposals) == 1
    assert "Chame plano_dia" in str(model.requests[1][-1]["content"])


def test_a_model_that_insists_on_inventing_is_not_shown(
    ctx: Context, registry: ModuleRegistry, day: Dispatch
) -> None:
    turn = Assistant(registry, FakeModel(say(INVENTED), say(INVENTED))).ask(ctx, "organiza meu dia")
    assert turn.reply == NO_PLAN


@pytest.mark.parametrize(
    ("said", "reply", "invented"),
    [
        ("organiza meu dia", INVENTED, True),
        ("Organize o meu dia de amanhã", "Às 9h estudo, às 11h30 academia.", True),
        ("onde encaixo minhas tarefas?", INVENTED, True),
        ("organiza meu dia", "De manhã, descanse. À tarde, ligue para o dentista.", True),
        ("organiza meu dia", "Claro! Você quer o de hoje ou o de amanhã?", False),
        ("que horas começa a aula?", "Das 19:00 às 22:00.", False),
        ("organiza as categorias dos gastos", INVENTED, False),
    ],
)
def test_what_is_an_invented_plan(said: str, reply: str, invented: bool) -> None:
    assert invented_plan(reply, said) is invented
