"""Metas e projetos: o progresso sai do que já está guardado, e a previsão só sai com base."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from jarvis.assistant.models import UndoState
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.goals.models import Goal
from tests.conftest import FIXED_NOW, Dispatch
from tests.unit.test_assistant import assistant, say, use

TODAY = date(2026, 11, 17)


def ok(dispatch: Dispatch, action: str, module: str = "metas", **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    data: Any = response.data
    return data


def fails(dispatch: Dispatch, action: str, why: str, **args: Any) -> None:
    response = dispatch("metas", action, **args)
    assert not response.ok and why in response.message, response.message


def later(days: int) -> datetime:
    return FIXED_NOW + timedelta(days=days)


def one(dispatch: Dispatch, days: int = 0) -> Goal:
    goals = ok(dispatch, "listar", now=later(days))
    assert len(goals) == 1
    return goals[0]


def trip(dispatch: Dispatch, **args: Any) -> Goal:
    sent: dict[str, Any] = {"title": "Viagem", "measure": "money", "target": 5000, **args}
    return ok(dispatch, "criar", **sent)


# --- Dinheiro que a pessoa anota ---


def test_money_adds_up_and_keeps_the_real_apart_from_the_forecast(dispatch: Dispatch) -> None:
    goal = trip(dispatch, current=1000, due="2027-06-30")
    assert (goal.current_text, goal.percent, goal.left_text) == ("R$ 1.000,00", 20, "R$ 4.000,00")
    assert goal.forecast is None and goal.needed_text is not None  # um dia só não é ritmo
    ok(dispatch, "anotar", goal="viagem", added="500", now=later(30))
    goal = one(dispatch, 30)
    assert goal.current == 150_000 and goal.pace_days == 30
    # 500 em 30 dias: faltam 3.500, ou 210 dias.
    assert goal.forecast == TODAY + timedelta(days=30 + 210)
    text = dispatch("metas", "listar", now=later(30)).message
    assert "ESTIMATIVA no ritmo dos últimos 30 dias" in text and "por mês" in text


def test_the_pace_slows_down_when_nothing_comes_in(dispatch: Dispatch) -> None:
    trip(dispatch, current=1000)
    ok(dispatch, "anotar", goal="viagem", added=500, now=later(20))
    before, after = one(dispatch, 20).forecast, one(dispatch, 60).forecast
    assert before and after and after - TODAY > (before - TODAY) * 2
    assert one(dispatch, 200).forecast is None  # três meses parados: não há ritmo


def test_a_total_replaces_and_an_older_note_does_not_undo_it(dispatch: Dispatch) -> None:
    trip(dispatch)
    assert one(dispatch).current is None and one(dispatch).current_text is None
    ok(dispatch, "anotar", goal="viagem", total=900)
    made = ok(dispatch, "anotar", goal="viagem", added=50, date="2026-11-10")
    assert made.goal.current == 90_000
    ok(dispatch, "desanotar", id=made.entry_id)
    assert [e.text for e in one(dispatch).entries] == ["R$ 900,00"]
    fails(dispatch, "desanotar", "não existe mais", id=made.entry_id)


def test_noting_needs_one_value_and_a_day_that_came(dispatch: Dispatch) -> None:
    trip(dispatch)
    fails(dispatch, "anotar", "um dos dois", goal="viagem")
    fails(dispatch, "anotar", "um dos dois", goal="viagem", added=1, total=2)
    fails(dispatch, "anotar", "ainda não chegou", goal="viagem", added=1, date="2026-11-18")
    fails(dispatch, "anotar", "não achada", goal="carro", added=1)


# --- Um número ---


def test_a_number_can_go_down(dispatch: Dispatch) -> None:
    weight: dict[str, Any] = {"title": "Peso", "measure": "number", "target": 78, "unit": "kg"}
    ok(dispatch, "criar", current="85", **weight)
    ok(dispatch, "anotar", goal="peso", total="81,5", now=later(35))
    goal = one(dispatch, 35)
    assert (goal.current_text, goal.left_text, goal.percent) == ("81,5 kg", "3,5 kg", 50)
    assert goal.forecast == TODAY + timedelta(days=70) and not goal.reached
    ok(dispatch, "anotar", goal="peso", total=77, now=later(40))
    assert one(dispatch, 40).reached and one(dispatch, 40).forecast is None


def test_a_number_that_only_adds(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Ler 12 livros", measure="number", target=12, unit="livros")
    for _ in range(3):
        ok(dispatch, "anotar", goal="ler 12 livros", added=1)
    goal = one(dispatch)
    assert (goal.current_text, goal.percent) == ("3 livros", 25)


def test_almost_there_is_not_there(dispatch: Dispatch) -> None:
    trip(dispatch, current="4999,99")
    assert one(dispatch).percent == 99 and not one(dispatch).reached


def test_reais_as_a_unit_is_money(dispatch: Dispatch) -> None:
    assert trip(dispatch, measure="number", unit="reais").target_text == "R$ 5.000,00"


# --- O que já existe no Jarvis ---


def test_follows_the_reserve(dispatch: Dispatch) -> None:
    trip(dispatch, title="Reserva", follows="reserve", target=6000)
    assert one(dispatch).current is None
    ok(dispatch, "atualizar_liberdade", "planejamento", reserve=3000)
    ok(dispatch, "atualizar_liberdade", "planejamento", reserve=4000, now=later(20))
    goal = one(dispatch, 20)
    assert (goal.current, goal.percent) == (400_000, 66)
    assert goal.forecast == TODAY + timedelta(days=60)
    fails(dispatch, "anotar", "anda sozinha", goal="reserva", added=10)


def test_follows_the_investments_and_says_when_it_is_an_estimate(
    dispatch: Dispatch, db: Database
) -> None:
    db.execute("INSERT INTO cdi_rates (date, rate) VALUES ('2026-11-01', 1400)")
    cdb: dict[str, Any] = {"name": "CDB", "kind": "cdi", "rate": 100, "balance": 1000}
    new = ok(dispatch, "novo", "investimentos", **cdb)
    ok(dispatch, "novo", "investimentos", **{**cdb, "name": "Outro", "balance": 500})
    first = new.investments[0].id
    saved: dict[str, Any] = {
        "title": "CDB cheio",
        "measure": "money",
        "target": 2000,
        "follows": "invested",
    }
    ok(dispatch, "salvar", investment_id=first, **saved)
    assert one(dispatch).current == 100_000 and one(dispatch).source == "CDB"
    ok(dispatch, "movimentar", "investimentos", investment="CDB", amount=200, now=later(20))
    goal = one(dispatch, 20)
    assert goal.current and goal.current > 120_000 and goal.estimated and goal.forecast
    ok(dispatch, "remover", "investimentos", id=first)
    gone = one(dispatch, 20)  # a meta não some junto, e não inventa um valor
    assert gone.current is None and gone.percent is None and "apagado" in gone.source


def test_a_new_investment_is_not_a_leap_in_the_pace(dispatch: Dispatch) -> None:
    trip(dispatch, title="Investir", follows="invested", target=100_000)
    ok(dispatch, "novo", "investimentos", name="Um", kind="other", balance=1000)
    ok(dispatch, "novo", "investimentos", name="Dois", kind="other", balance=9000, now=later(20))
    goal = one(dispatch, 30)
    assert goal.current == 1_000_000 and goal.forecast is None


def test_adds_up_a_habit_from_the_day_it_was_created(dispatch: Dispatch) -> None:
    study = "Estudo de inglês"
    ok(dispatch, "salvar_habito", "rotina", name=study, unit="minutes")
    ok(dispatch, "registrar", "rotina", habit=study, amount=50, date="2026-11-16")
    ok(dispatch, "criar", title="Inglês", measure="habit", habit=study, target=100)
    ok(dispatch, "registrar", "rotina", habit=study, amount=90)
    goal = one(dispatch)
    assert (goal.current_text, goal.target_text) == ("1h30", "100h")
    assert goal.percent == 1 and goal.habit == study


def test_a_habit_goal_needs_a_habit_that_exists(dispatch: Dispatch) -> None:
    sent: dict[str, Any] = {"title": "Voar", "measure": "habit", "target": 10}
    fails(dispatch, "criar", "Hábitos da rotina", **sent)
    fails(dispatch, "criar", "Hábitos da rotina", habit="voar", **sent)


def test_the_name_of_the_goal_may_say_the_habit(dispatch: Dispatch) -> None:
    for name in ("Estudo", "Leitura"):
        ok(dispatch, "salvar_habito", "rotina", name=name, unit="minutes")
    sent: dict[str, Any] = {"measure": "habit", "target": 100}
    assert ok(dispatch, "criar", title="100 horas de estudo", **sent).habit == "Estudo"
    fails(dispatch, "criar", "Qual hábito", title="Estudo e leitura", **sent)


# --- Projetos ---


def test_steps_are_common_tasks(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Reformar o quarto", measure="steps", target=3, unit="kg")
    assert one(dispatch).target is None and one(dispatch).percent is None
    first = ok(dispatch, "passo", goal="quarto", title="Medir a parede", due_date="2026-11-20")
    second = ok(dispatch, "passo", goal="quarto", title="Comprar tinta")
    assert [t.title for t in ok(dispatch, "listar", "tarefas")] == [
        "Medir a parede",
        "Comprar tinta",
    ]
    ok(dispatch, "feito", "tarefas", id=first.task_id)
    goal = one(dispatch)
    assert (goal.percent, goal.current, goal.target) == (50, 1, 2)
    assert "próximos passos: Comprar tinta" in dispatch("metas", "listar").message
    ok(dispatch, "remover", "tarefas", id=second.task_id)
    assert one(dispatch).reached  # o que saiu da lista sai da conta
    kept = dispatch("metas", "remover", goal="quarto")
    assert "continuam na lista" in kept.message
    assert len(ok(dispatch, "listar", "tarefas", filter="all")) == 1


def test_any_goal_may_have_steps(dispatch: Dispatch) -> None:
    trip(dispatch, current=1000)
    ok(dispatch, "passo", goal="viagem", title="Tirar o passaporte")
    assert one(dispatch).percent == 20 and len(one(dispatch).steps) == 1


# --- Mudar, concluir, apagar ---


def test_change_finish_and_reopen(dispatch: Dispatch) -> None:
    trip(dispatch, due="2027-01-10")
    goal = ok(dispatch, "mudar", goal="viagem", title="Chile", target="6.000", due=None)
    assert (goal.title, goal.target, goal.due) == ("Chile", 600_000, None)
    assert ok(dispatch, "mudar", goal="chile", done=True).done_on == TODAY
    fails(dispatch, "passo", "já foi concluída", goal="chile", title="x")
    trip(dispatch, title="Chile")  # o nome fica livre para outra
    assert ok(dispatch, "anotar", goal="chile", added=5).goal.done_on is None
    fails(dispatch, "mudar", "Já existe", goal=f"#{goal.id}", title="chile")
    fails(dispatch, "mudar", "Nada para mudar", goal="chile")
    fails(dispatch, "mudar", "já passou", goal="chile", due="2026-01-01")


def test_editing_keeps_the_day_it_started_and_the_notes(dispatch: Dispatch) -> None:
    goal = trip(dispatch, current=1000)
    sent: dict[str, Any] = {"id": goal.id, "title": "Praia", "measure": "money", "target": 100}
    changed = ok(dispatch, "salvar", now=later(5), **sent)
    assert changed.started == TODAY and changed.current == 100_000 and changed.reached
    fails(dispatch, "salvar", "não muda depois", **{**sent, "measure": "steps"})
    fails(dispatch, "salvar", "anote um total", current=5, **sent)
    fails(dispatch, "salvar", "não encontrada", **{**sent, "id": 99})


@pytest.mark.parametrize(
    ("args", "why"),
    [
        ({"target": None}, "Falta o alvo"),
        ({"target": 0}, "maior que zero"),
        ({"due": "2026-11-16"}, "já passou"),
        ({"title": "  "}, ""),
    ],
)
def test_refuses_with_a_reason(dispatch: Dispatch, args: dict[str, Any], why: str) -> None:
    sent = {"title": "Viagem", "measure": "money", "target": 5000, **args}
    fails(dispatch, "criar", why, **sent)
    assert dispatch("metas", "listar").data == []


def test_no_two_open_goals_with_the_same_name(dispatch: Dispatch) -> None:
    trip(dispatch)
    fails(dispatch, "criar", "Já existe", title="VIÁGEM", measure="money", target=1)
    trip(dispatch, title="Viagem ao Chile")
    assert ok(dispatch, "anotar", goal="viagem", added=1).goal.title == "Viagem"
    fails(dispatch, "anotar", "Mais de uma", goal="via", added=1)


def test_a_missed_date_is_not_a_failure(dispatch: Dispatch) -> None:
    trip(dispatch, due="2026-11-20")
    goal = one(dispatch, 10)
    assert goal.needed_text is None and goal.due == date(2026, 11, 20)
    assert "atras" not in dispatch("metas", "listar", now=later(10)).message


def test_search_finds_it(dispatch: Dispatch) -> None:
    trip(dispatch, title="Câmbio do carro")
    (hit,) = ok(dispatch, "tudo", "busca", text="cambio")
    assert (hit.kind, hit.title, hit.done) == ("goal", "Câmbio do carro", False)


# --- No tempo ---


def points(dispatch: Dispatch, goal: str, days: int) -> list[tuple[str, int | None]]:
    series = ok(dispatch, "historico", goal=goal, now=later(days))
    return [(p.end.isoformat(), p.value) for p in series.points]


def test_the_line_of_a_goal_starts_where_the_notes_start(dispatch: Dispatch) -> None:
    trip(dispatch)
    assert points(dispatch, "viagem", 0) == []
    ok(dispatch, "anotar", goal="viagem", added=100)
    ok(dispatch, "anotar", goal="viagem", added=50, now=later(2))
    assert points(dispatch, "viagem", 3) == [
        ("2026-11-17", 10_000),
        ("2026-11-18", 10_000),
        ("2026-11-19", 15_000),
        ("2026-11-20", 15_000),
    ]
    year = points(dispatch, "viagem", 400)
    assert len(year) <= 27 and year[-1] == ("2027-12-22", 15_000)
    series = ok(dispatch, "historico", goal="viagem")
    assert series.target.text == "R$ 5.000,00" and series.unit == "money"


def test_each_source_has_its_line(dispatch: Dispatch) -> None:
    ok(dispatch, "salvar_habito", "rotina", name="Leitura", unit="pages")
    ok(dispatch, "criar", title="Páginas", measure="habit", habit="Leitura", target=300)
    ok(dispatch, "registrar", "rotina", habit="Leitura", amount=10)
    ok(dispatch, "registrar", "rotina", habit="Leitura", amount=5, now=later(1))
    assert [v for _, v in points(dispatch, "páginas", 1)] == [10, 15]
    ok(dispatch, "atualizar_liberdade", "planejamento", reserve=3000)
    trip(dispatch, title="Reserva", follows="reserve")
    assert [v for _, v in points(dispatch, "reserva", 1)] == [300_000, 300_000]
    ok(dispatch, "novo", "investimentos", name="Fundo", kind="other", balance=900)
    trip(dispatch, title="Investir", follows="invested")
    assert [v for _, v in points(dispatch, "investir", 1)] == [90_000, 90_000]
    ok(dispatch, "criar", title="Reforma", measure="steps")
    step = ok(dispatch, "passo", goal="reforma", title="Pintar")
    ok(dispatch, "feito", "tarefas", id=step.task_id)
    assert points(dispatch, "reforma", 0) == [("2026-11-17", 1)]


# --- Pela conversa ---


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, datetime(2026, 11, 17, 15, tzinfo=UTC))


def test_what_the_ai_does_alone_can_be_undone(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    bot = assistant(
        registry,
        use(("metas_criar", {"title": "Viagem", "measure": "money", "target": 5000})),
        say("Criei."),
        use(("metas_anotar", {"goal": "Viagem", "added": 300})),
        say("Anotado."),
        use(("metas_passo", {"goal": "Viagem", "title": "Ver as passagens"})),
        say("Pronto."),
    )
    said = ["quero juntar 5 mil para a viagem", "guardei 300 para a viagem", "passo: ver passagens"]
    turns = [bot.ask(ctx, text) for text in said]
    assert [t.actions[0].undo for t in turns] == [UndoState.ready] * 3
    bot.undo(ctx, turns[2].id, 0)
    assert dispatch("tarefas", "listar").data == [] and one(dispatch).steps == []
    bot.undo(ctx, turns[1].id, 0)
    assert one(dispatch).current is None
    bot.undo(ctx, turns[0].id, 0)
    assert dispatch("metas", "listar").data == []


def test_an_invented_value_waits_for_the_ok(ctx: Context, registry: ModuleRegistry) -> None:
    call = use(("metas_criar", {"title": "Viagem", "measure": "money", "target": 8000}))
    turn = assistant(registry, call, say("Criei.")).ask(ctx, "quero juntar para a viagem")
    (card,) = turn.proposals
    assert card.title == "Cria uma meta" and "Alvo: 8.000" in card.changes


def test_a_change_is_a_card_about_that_goal(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    trip(dispatch, title="Peso", measure="number", unit="kg", target=78, current=85)
    call = use(("metas_mudar", {"goal": "peso", "target": "77,5"}))
    turn = assistant(registry, call, say("Aguardo o ok.")).ask(ctx, "muda a meta de peso para 77,5")
    (card,) = turn.proposals
    assert card.target == "Peso (85 kg)" and card.changes == ["Alvo: 77,50"]
    dispatch("metas", "mudar", goal="peso", title="Balança")
    after = assistant(registry).decide(ctx, card.id, True)
    assert after.proposals[0].status == "done" and one(dispatch).target_text == "77,5 kg"
