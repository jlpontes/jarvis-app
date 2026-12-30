"""O plano de estudos da semana. FIXED_NOW é terça-feira, 17/11/2026, 12:00."""

from datetime import date, timedelta
from typing import Any

import pytest

from jarvis.assistant.guards import asks_study, invented_plan
from jarvis.assistant.models import ProposalStatus, UndoState
from jarvis.assistant.service import NO_STUDY, PLAN_READY, Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.dayplan.study import spread
from tests.conftest import FIXED_NOW, Dispatch
from tests.unit.test_assistant import FakeModel, say, use
from tests.unit.test_dayplan import ok

NEXT = "2026-11-25"  # uma quarta da semana seguinte


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


def exam(dispatch: Dispatch, title: str, day: str) -> None:
    ok(dispatch, "agenda", "criar", title=title, date=day, start_time="19:00")


def study(dispatch: Dispatch, **args: Any) -> list[tuple[str, str, str]]:
    data = ok(dispatch, "plano", "estudos", **args).data
    return [(f"{s.date:%d/%m}", s.start, s.title) for s in data.sessions]


def test_nothing_to_study_asks_for_the_subjects(dispatch: Dispatch) -> None:
    said = ok(dispatch, "plano", "estudos")
    assert said.data.sessions == [] and said.message.endswith("?")


def test_an_exam_gets_three_spread_sessions_before_it(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-27")  # sexta da semana seguinte
    title = "Estudar: Prova de Cálculo"
    assert study(dispatch, week=NEXT) == [
        ("23/11", "18:00", title),
        ("25/11", "18:00", title),
        ("26/11", "18:00", title),
    ]
    assert ok(dispatch, "tarefas", "listar").data == []  # propor não grava


def test_never_on_the_day_of_the_exam_or_after(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-19")
    assert [day for day, *_ in study(dispatch)] == ["17/11", "18/11"]


def test_subjects_the_person_said(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-27")
    exam(dispatch, "Prova de História", "2026-11-26")
    found = study(dispatch, week=NEXT, subjects=["cálculo", "Física"])
    names = [title for *_, title in found]
    assert names.count("Estudar: Prova de Cálculo") == 3 and names.count("Estudar: Física") == 1
    assert len(names) == 4  # História não foi pedida


def test_at_most_one_a_day_and_five_a_week(dispatch: Dispatch) -> None:
    subjects = ["Cálculo", "Física", "História", "Química", "Redes", "Banco", "Ética"]
    data = ok(dispatch, "plano", "estudos", week=NEXT, subjects=subjects).data
    days = [s.date for s in data.sessions]
    assert len(days) == len(set(days)) == 5
    assert data.left == ["Banco", "Ética"]


def test_what_is_already_marked_counts(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-27")
    ok(dispatch, "tarefas", "add", title="Estudar cálculo", due_date="2026-11-24")
    said = ok(dispatch, "plano", "estudos", week=NEXT)
    assert len(said.data.sessions) == 2
    assert date(2026, 11, 24) not in [s.date for s in said.data.sessions]
    assert "Já estava marcado: Estudar cálculo (24/11)" in said.message


def test_classes_of_the_week_when_there_is_no_exam(dispatch: Dispatch) -> None:
    ok(dispatch, "agenda", "criar", title="Aula de Redes", date="2026-11-23", start_time="18:00",
       end_time="22:00", weekly=True)  # fmt: skip
    ok(dispatch, "agenda", "criar", title="Terapia", date="2026-11-24", start_time="18:00",
       end_time="19:00", weekly=True)  # fmt: skip
    [(day, _, title)] = study(dispatch, week=NEXT)
    assert title == "Estudar: Redes" and day != "23/11"  # nesse dia a noite é da aula


def test_a_past_week(dispatch: Dispatch) -> None:
    assert not dispatch("plano", "estudos", week="2026-11-10").ok


def test_spread() -> None:
    assert spread([1, 2, 3, 4, 5], 3) == [1, 3, 5]
    assert spread([1, 2, 3], 1) == [2] and spread([1], 3) == [1]


def test_one_ok_marks_and_one_undo_removes(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-27")
    ok(dispatch, "tarefas", "add", title="Comprar pão")
    model = FakeModel(use(("plano_estudos", {"week": NEXT})), say("Três sessões antes da prova."))
    jarvis = Assistant(registry, model)
    turn = jarvis.ask(ctx, "prepara meu plano de estudos da semana que vem")
    [card] = turn.proposals
    assert (card.title, card.target) == ("Marcar os estudos", "De 23/11 a 29/11")
    assert card.changes[0] == "Segunda, 23/11, 18:00 Estudar: Prova de Cálculo"

    marked = jarvis.decide(ctx, card.id, True)
    assert marked.proposals[0].status is ProposalStatus.done
    assert len(ok(dispatch, "tarefas", "listar").data) == 4
    position = marked.proposals[0].position
    assert position is not None and marked.actions[position].undo is UndoState.ready
    message, _ = jarvis.undo(ctx, turn.id, position)
    assert "saíram das tarefas" in message
    assert [t.title for t in ok(dispatch, "tarefas", "listar").data] == ["Comprar pão"]


def test_marking_twice_or_too_late(dispatch: Dispatch) -> None:
    sessions = [{"title": "Estudar: Física", "date": "2026-11-18", "start": "18:00"}]
    assert ok(dispatch, "plano", "marcar_estudos", sessions=sessions).data.marked
    again = ok(dispatch, "plano", "marcar_estudos", sessions=sessions)
    assert again.data.marked == [] and "já existe" in again.message
    late = dispatch("plano", "marcar_estudos", now=FIXED_NOW + timedelta(days=3), sessions=sessions)
    assert late.data is not None and late.data.marked == []


@pytest.mark.parametrize(
    "said",
    ["prepara meu plano de estudos", "monta um cronograma de estudos", "organiza meus estudos"],
)
def test_asking_for_a_study_plan(said: str) -> None:
    assert asks_study(said) and invented_plan("Segunda às 19h, Cálculo.", said)


@pytest.mark.parametrize("said", ["estudei 40 minutos", "o que eu estudei?", "vou estudar agora"])
def test_not_asking_for_one(said: str) -> None:
    assert not asks_study(said)


def test_an_invented_study_plan_is_refused(ctx: Context, registry: ModuleRegistry) -> None:
    made_up = say("Segunda às 19h: Cálculo. Terça às 20h: Física.")
    turn = Assistant(registry, FakeModel(made_up, made_up)).ask(ctx, "monta meu plano de estudos")
    assert turn.reply == NO_STUDY


def test_subjects_without_a_date_are_spread(dispatch: Dispatch) -> None:
    found = study(dispatch, week=NEXT, subjects=["Cálculo", "Redes"])
    assert [(day, title) for day, _, title in found] == [
        ("23/11", "Estudar: Cálculo"),
        ("29/11", "Estudar: Redes"),
    ]


def test_the_plan_is_ready_even_when_the_model_talks_about_it_badly(
    ctx: Context, registry: ModuleRegistry
) -> None:
    order = use(("plano_estudos", {"subjects": ["Redes"]}))
    waiting = "O plano espera a sua confirmação no cartão."
    turn = Assistant(registry, FakeModel(order, say(waiting))).ask(ctx, "monta um plano de estudos")
    assert turn.reply == waiting and len(turn.proposals) == 1
    claims = say("Marquei os estudos.")
    jarvis = Assistant(registry, FakeModel(order, claims, claims))
    assert jarvis.ask(ctx, "monta um plano de estudos").reply == PLAN_READY
