"""O assistente com uma IA falsa: respostas combinadas, nenhuma chamada de verdade."""

import json
import threading
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.api.app import create_app
from jarvis.assistant.guards import (
    amounts_in,
    doubt_about,
    false_claim,
    forgotten_time,
    mistake_in,
    plain_answer,
    unrelated,
)
from jarvis.assistant.llm import Message, ModelReply, OllamaModel, Tool, ToolCall
from jarvis.assistant.models import ProposalStatus
from jarvis.assistant.progress import Stop
from jarvis.assistant.prompt import system_prompt
from jarvis.assistant.service import NOTHING_DONE, WAITING, WAITING_REST, Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.assistant.tools import CARD_TITLES, card_title, describe_changes, tool_map, tool_schema
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.dates import date_notes
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.agenda.models import AbsenceArgs
from jarvis.modules.investments.models import CdiArgs, EditInvestmentArgs
from jarvis.modules.planning.models import PayBillArgs
from jarvis.modules.routine.models import CheckinArgs
from jarvis.modules.tasks.models import AddTaskArgs
from tests.conftest import FIXED_NOW, TEST_PASSWORD, Dispatch


class FakeModel:
    """Devolve as respostas combinadas, na ordem, e guarda o que recebeu."""

    def __init__(self, *replies: ModelReply | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[list[Message]] = []
        self.tools: list[Tool] = []

    def chat(
        self, messages: list[Message], tools: list[Tool], stop: Stop | None = None
    ) -> ModelReply:
        self.requests.append(messages)
        self.tools = tools
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def look(
        self, prompt: str, image: str, schema: dict[str, Any], limit: int = 400
    ) -> dict[str, Any]:
        raise NotImplementedError


def say(text: str) -> ModelReply:
    return ModelReply(text)


def use(*calls: tuple[str, dict[str, Any]]) -> ModelReply:
    return ModelReply("", [ToolCall(name, args) for name, args in calls])


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings) -> Context:
    ConversationStore.init(db)
    return Context.create(db, settings.zone, FIXED_NOW)


def assistant(registry: ModuleRegistry, *replies: ModelReply | Exception) -> Assistant:
    return Assistant(registry, FakeModel(*replies), "Ana")


def test_plain_conversation(ctx: Context, registry: ModuleRegistry) -> None:
    turn = assistant(registry, say("Olá!")).ask(ctx, "oi")
    assert (turn.reply, turn.actions, turn.proposals) == ("Olá!", [], [])


def test_creates_directly_and_reports_what_really_happened(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    jarvis = assistant(
        registry,
        use(("tarefas_add", {"title": "Pagar a luz", "due_date": "2026-11-20"})),
        say("Anotado."),
    )
    turn = jarvis.ask(ctx, "me lembra de pagar a luz sexta")
    assert turn.reply == "Anotado."
    assert [(a.action, a.ok) for a in turn.actions] == [("add", True)]
    listed = dispatch("tarefas", "listar").data
    assert listed is not None and listed[0].title == "Pagar a luz"


@pytest.mark.parametrize("approve", [True, False])
def test_removing_waits_for_the_ok(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, approve: bool
) -> None:
    dispatch("tarefas", "add", title="Comprar pão")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Espero seu ok."))
    turn = jarvis.ask(ctx, "apaga a tarefa do pão")

    assert turn.actions == [] and len(turn.proposals) == 1
    proposal = turn.proposals[0]
    assert proposal.status is ProposalStatus.pending
    assert proposal.target is not None and "Comprar pão" in proposal.target
    assert len(dispatch("tarefas", "listar").data or []) == 1  # nada mudou ainda

    decided = jarvis.decide(ctx, proposal.id, approve).proposals[0]
    assert decided.status is (ProposalStatus.done if approve else ProposalStatus.rejected)
    assert len(dispatch("tarefas", "listar").data or []) == (0 if approve else 1)
    with pytest.raises(JarvisError):  # o segundo toque não executa de novo
        jarvis.decide(ctx, proposal.id, True)


def test_editing_shows_what_will_change(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Dentista", due_date="2026-11-18")
    jarvis = assistant(
        registry,
        use(("tarefas_editar", {"id": 1, "due_date": "remover", "priority": "alta", "title": ""})),
        say("Ok?"),
    )
    proposal = jarvis.ask(ctx, "tira o prazo do dentista e põe alta").proposals[0]
    # title="" é "não falei": não vira mudança.
    assert proposal.changes == ["Prazo: nenhum", "Prioridade: alta"]
    jarvis.decide(ctx, proposal.id, True)
    listed: Any = dispatch("tarefas", "listar").data
    task = listed[0]
    assert (task.title, task.due_date, task.priority) == ("Dentista", None, "high")


def test_unknown_target_goes_back_to_the_model(ctx: Context, registry: ModuleRegistry) -> None:
    model = FakeModel(use(("tarefas_remover", {"id": 9})), say("Não achei essa."))
    turn = Assistant(registry, model).ask(ctx, "apaga a 9")
    assert turn.proposals == []
    assert "não encontrada" in model.requests[1][-1]["content"]


def test_amount_that_nobody_said_becomes_a_proposal(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    jarvis = assistant(
        registry,
        use(
            ("financas_add", {"description": "almoço", "amount": 32.5}),
            ("financas_add", {"description": "uber", "amount": 99}),
        ),
        say("Um registrado, outro espera."),
    )
    turn = jarvis.ask(ctx, "gastei 32,50 no almoço e uns trocados de uber")
    assert [a.message for a in turn.actions if "almoço" in a.message]
    assert len(turn.actions) == 1 and len(turn.proposals) == 1
    assert "Valor: R$ 99,00" in turn.proposals[0].changes
    assert len(dispatch("financas", "listar").data or []) == 1


def test_money_is_never_recorded_in_the_future(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    def spend(day: str) -> ModelReply:
        return use(("financas_add", {"description": "Gasolina", "amount": 60, "date": day}))

    jarvis = assistant(registry, spend("2026-11-19"), spend("2026-11-12"), say("Registrado."))
    turn = jarvis.ask(ctx, "quinta gastei 60 com gasolina")
    assert len(turn.actions) == 1
    listed = dispatch("financas", "listar").data
    assert listed is not None and [m.date.isoformat() for m in listed] == ["2026-11-12"]


def test_the_hour_of_a_reminder_is_not_lost(ctx: Context, registry: ModuleRegistry) -> None:
    task = {"title": "Levar o lixo", "repeat": "toda segunda"}
    call, fixed = use(("tarefas_add", task)), use(("tarefas_add", {**task, "due_time": "20:00"}))
    said = "me lembra toda segunda às 20h de levar o lixo"

    turn = assistant(registry, call, fixed, say("Anotado.")).ask(ctx, said)
    assert [a.message for a in turn.actions] == [
        "Tarefa #1 adicionada: Levar o lixo (seg 23/11 às 20:00, toda segunda)"
    ]
    # A IA insistiu: a hora era de outra coisa, e a tarefa entra como veio.
    other = "me lembra de levar o documento na consulta das 9h"
    call = use(("tarefas_add", {"title": "Levar o documento"}))
    turn = assistant(registry, call, call, say("Anotado.")).ask(ctx, other)
    assert [a.message for a in turn.actions] == ["Tarefa #2 adicionada: Levar o documento"]


def test_repeated_calls_run_once(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    call = use(("tarefas_add", {"title": "x"}))
    assistant(registry, call, call, call, say("feito")).ask(ctx, "anota x")
    assert len(dispatch("tarefas", "listar").data or []) == 1


def test_endless_loop_is_cut(ctx: Context, registry: ModuleRegistry) -> None:
    calls = [use(("tarefas_add", {"title": f"t{i}"})) for i in range(20)]
    turn = assistant(registry, *calls).ask(ctx, "x")
    assert turn.reply == "Pronto." and len(turn.actions) == 6


def test_bad_calls_are_explained_to_the_model(ctx: Context, registry: ModuleRegistry) -> None:
    model = FakeModel(
        use(("nao_existe", {}), ("tarefas_add", {}), ("tarefas_add", {"title": "x", "cor": 1})),
        say("Desculpe."),
    )
    turn = Assistant(registry, model).ask(ctx, "x")
    contents = [m["content"] for m in model.requests[1] if m["role"] == "tool"]
    assert len(contents) == 3 and all(c.startswith("Erro:") for c in contents)
    assert turn.actions == [] and turn.proposals == []


def test_failure_before_doing_anything_leaves_no_trace(
    ctx: Context, registry: ModuleRegistry
) -> None:
    jarvis = assistant(registry, JarvisError("IA desligada"))
    with pytest.raises(JarvisError, match="desligada"):
        jarvis.ask(ctx, "oi")
    assert jarvis.history(ctx) == []


def test_failure_after_an_action_still_tells_what_was_done(
    ctx: Context, registry: ModuleRegistry
) -> None:
    jarvis = assistant(registry, use(("tarefas_add", {"title": "x"})), JarvisError("Caiu."))
    turn = jarvis.ask(ctx, "anota x")
    assert len(turn.actions) == 1 and "Caiu." in turn.reply


@pytest.mark.parametrize(
    ("said", "related"),
    [
        ("já liguei pro dentista", True),
        ("LIGUEI", True),
        ("já almocei", False),
        ("já tomei banho", False),
        ("a primeira já foi", True),
        ("essa eu já fiz", True),
        ("conclui a 1", True),
        ("pronto", True),
    ],
)
def test_done_needs_the_person_to_mean_that_task(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, said: str, related: bool
) -> None:
    dispatch("tarefas", "add", title="Ligar para o dentista")
    reply = "Falta o seu ok." if related else "Boa."
    jarvis = assistant(registry, use(("tarefas_feito", {"id": 1})), say(reply))
    assert len(jarvis.ask(ctx, said).proposals) == (1 if related else 0)


@pytest.mark.parametrize(
    ("reply", "changed", "proposed", "false"),
    [
        ("Marquei como feito. Aguardo seu ok no cartão.", False, False, True),
        ("Anotei para sexta.", False, False, True),
        ("Anotei para sexta.", True, False, False),
        ("Estou esperando o seu ok.", True, False, True),
        ("Estou esperando o seu ok.", False, True, False),
        ("Registrado o gasto de 60 com gasolina.", False, False, True),
        ("A tarefa concluída ontem foi a da luz.", False, False, False),
        ("Você tem 2 tarefas para hoje.", False, False, False),
        ("Quanto foi o almoço?", False, False, False),
        ("Beleza, anotado.", False, False, True),
        ("Entendido. Vou criar o lembrete para você agora.", False, False, True),
        ("Vou anotar. Qual foi o valor?", False, False, False),
        ("Entendido. Vou colocar o modo caótico para hoje.", False, False, True),
        ("Não vou mudar nada.", False, False, False),
    ],
)
def test_false_claim(reply: str, changed: bool, proposed: bool, false: bool) -> None:
    assert (false_claim(reply, changed=changed, proposed=proposed) is not None) is false


def test_already_done_needs_someone_to_have_looked() -> None:
    lie = "Boa! Já está na lista de tarefas concluídas."
    assert false_claim(lie, changed=False, proposed=False) == "que já estava feito"
    assert false_claim(lie, changed=False, proposed=False, looked=True) is None
    ask = "Já foi concluída ou quer que eu marque?"
    assert false_claim(ask, changed=False, proposed=False) is None


def test_an_item_may_be_pointed_at_without_its_name() -> None:
    target = "sábado 26/12 20:00 Cinema com a Bia #1"
    assert not unrelated(target, ["cancela o compromisso de amanhã"])
    assert not unrelated(target, ["desmarca o evento de sábado à noite, por favor"])
    assert not unrelated(target, ["desmarca o que eu tenho amanhã à noite"])
    assert unrelated(target, ["cancela o compromisso do dentista"])
    assert unrelated(target, ["cancela o jantar de amanhã"])
    assert unrelated(target, ["oi"])


@pytest.mark.parametrize(
    ("reply", "false"),
    [
        ("Ok, o compromisso Cinema com a Bia de amanhã foi cancelado.", True),
        ("Cancelei o cinema.", True),
        ("Entendido. Já configurei sua meta de leitura.", True),
        ("Ok, cinema com a Bia cancelado.", True),
        ("Você tem o cinema; o jantar cancelado era na sexta.", False),
        ("Pronto, cancelado.", True),
        ("Quer que eu veja se o cinema foi cancelado?", False),
        ("Seu almoço foi registrado ontem.", False),
        ("O cinema não foi cancelado.", False),
        ("Não cancelei nada, pode ficar tranquilo.", False),
        ("Não achei o jantar, mas cancelei o cinema.", True),
    ],
)
def test_saying_it_was_canceled_is_a_claim(reply: str, false: bool) -> None:
    claim = false_claim(reply, changed=False, proposed=False, looked=True)
    assert (claim is not None) is false


@pytest.mark.parametrize(
    ("said", "time", "sure"),
    [
        ("amanhã tenho médico às 10h, me lembra 1 hora antes", "09:00", True),
        ("amanhã tenho médico às 10h, me lembra uma hora e meia antes", "09:00", False),
        ("amanhã tenho médico às 10h, me avisa 30 minutos antes", "09:30", True),
        ("amanhã tenho médico às 10h, me avisa meia hora antes", "09:30", True),
        ("amanhã tenho médico às 10h", "09:00", False),
        ("amanhã tenho médico às 10h, me lembra 1 hora antes", "08:00", False),
    ],
)
def test_an_hour_before_is_a_sum_and_not_a_guess(said: str, time: str, sure: bool) -> None:
    args = AddTaskArgs(title="Médico", due_date=date(2030, 1, 10), due_time=time)
    assert (doubt_about(args, [said], FIXED_NOW) is None) is sure


@pytest.mark.parametrize(
    ("said", "nothing"),
    [
        ("não treinei, acordei tarde", True),
        ("hoje não vou treinar", True),
        ("não consegui estudar hoje, tô cansado", True),
        ("pulei a academia", True),
        ("hoje foi sem leitura", True),
        ("não treinei, mas estudei 40 minutos", False),
        ("treinei e não estudei", False),
        ("treinei", False),
        ("vou treinar amanhã", True),
        ("quero registrar 30 minutos de leitura", False),
        ("falta marcar a academia de hoje", False),
        ("queria ter estudado hoje", True),
        ("li 10 páginas, não precisa lembrar", False),
        ("estudei 40 minutos sem parar", False),
        ("esqueci de marcar que treinei ontem", False),
        ("esqueci de tomar os suplementos", True),
    ],
)
def test_what_was_not_done_is_not_a_checkin(said: str, nothing: bool) -> None:
    about = {"estud": "Estudo", "leitura": "Leitura", "li ": "Leitura", "suplem": "Suplementos"}
    habit = next(
        (h for word, h in about.items() if word in said and not said.startswith("treinei")),
        "Treino",
    )
    mistake = mistake_in(CheckinArgs(habit=habit), FIXED_NOW, said)
    assert (mistake is not None) is nothing


@pytest.mark.parametrize(
    ("said", "wrong"),
    [
        ("não paguei a internet ainda", True),
        ("vou pagar a internet amanhã", True),
        ("falta pagar a internet", True),
        ("paguei a internet?", True),
        ("luz paga, internet não", True),
        ("paguei a internet", False),
        ("internet paga", False),
        ("paguei a internet e vou pagar a luz amanhã", False),
    ],
)
def test_a_bill_not_paid_yet_is_not_paid(said: str, wrong: bool) -> None:
    mistake = mistake_in(PayBillArgs(bill="Internet"), FIXED_NOW, said)
    assert (mistake is not None) is wrong


def test_the_card_speaks_to_the_person(registry: ModuleRegistry) -> None:
    known = {
        f"{module.name}.{info.name}": card_title(module.name, info.name, info.description)
        for module in registry.list()
        for info in module.actions()
        if info.for_ai and not info.reads
    }
    assert known["agenda.criar"] == "Marca um compromisso na agenda"
    assert known["planejamento.mudar_conta"].endswith("receita fixa")
    assert set(CARD_TITLES) <= set(known)
    for title in known.values():
        assert title and "=" not in title and len(title) <= 100, title


def test_asking_again_leaves_one_card(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Pagar o IPVA")

    def ask(text: str, **changes: Any) -> int:
        jarvis = assistant(registry, use(("tarefas_editar", {"id": 1, **changes})), say("Ok."))
        [card] = jarvis.ask(ctx, text).proposals
        return card.id

    first = ask("o ipva é dia 15", due_date="2030-01-15")
    urgent = ask("o ipva é urgente", priority="high")
    second = ask("não, o ipva é dia 20", due_date="2030-01-20")
    cards = {p.id: p.status for t in ConversationStore(ctx.db).recent(9) for p in t.proposals}
    assert cards[first] is ProposalStatus.replaced
    assert cards[urgent] is cards[second] is ProposalStatus.pending
    with pytest.raises(JarvisError):
        assistant(registry).decide(ctx, first, True)


@pytest.mark.parametrize(
    ("reply", "shown"),
    [
        ("Pronto, prioridade de urgência definida.", WAITING),
        ("Pronto, tarefas movidas para amanhã.", WAITING),
        ("Mudei para sexta. Só confirma no cartão.", "Só confirma no cartão."),
        ("Falta só o seu ok para mudar.", "Falta só o seu ok para mudar."),
        ("O IPVA vence dia 20. Já mudei.", f"O IPVA vence dia 20. {WAITING}"),
        ("Já mudei. Quer pôr uma hora?", "Quer pôr uma hora?"),
        ("Quer mudar a hora também?", "Quer mudar a hora também?"),
    ],
)
def test_with_only_a_card_nothing_is_done(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, reply: str, shown: str
) -> None:
    dispatch("tarefas", "add", title="Pagar o IPVA")
    edit = use(("tarefas_editar", {"id": 1, "priority": "high"}))
    assert assistant(registry, edit, say(reply)).ask(ctx, "o ipva é urgente").reply == shown


def test_a_waiting_card_is_not_something_done(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Comprar pão")
    remove = ("tarefas_remover", {"id": 1})
    only = assistant(registry, use(remove), say("Feito. Já removi da lista."))
    assert only.ask(ctx, "tira o pão da lista").reply == WAITING
    both = assistant(
        registry, use(remove, ("tarefas_add", {"title": "Comprar leite"})), say("Anotei e removi.")
    )
    reply = both.ask(ctx, "tira o pão da lista e põe comprar leite").reply
    assert reply == f"Anotei e removi. {WAITING_REST}"


def test_a_forgotten_time_respects_the_hour_before() -> None:
    args = AddTaskArgs(title="Médico", due_date=date(2030, 1, 10))
    said = "amanhã tenho médico às 10h, me lembra 1 hora antes"
    assert forgotten_time(args, said, FIXED_NOW) == "09:00"


def test_a_false_claim_gets_one_chance_to_be_fixed(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Ligar para o dentista")
    fixed = assistant(
        registry,
        use(("tarefas_listar", {})),
        say("Marquei como feito."),
        use(("tarefas_feito", {"id": 1})),
        say("Estou esperando o seu ok."),
    ).ask(ctx, "já liguei pro dentista")
    assert len(fixed.proposals) == 1 and fixed.reply == "Estou esperando o seu ok."

    stubborn = assistant(registry, say("Anotei!"), say("Já anotei!")).ask(ctx, "anota aí")
    assert stubborn.reply == NOTHING_DONE and stubborn.actions == []


def _ollama(
    statuses: list[int], texts: tuple[str, ...] = ("oi", "oi", "oi")
) -> tuple[TCPServer, list[Any]]:
    """Um Ollama de mentira que responde com os status dados, na ordem."""
    seen: list[Any] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            seen.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            body = json.dumps({"message": {"content": texts[len(seen) - 1]}}).encode()
            self.send_response(statuses[len(seen) - 1])
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = TCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


@pytest.mark.parametrize(
    ("statuses", "works", "calls"),
    [([500, 200], True, 2), ([500] * 3, False, 3), ([404], False, 1)],
)
def test_unreadable_model_output_is_retried(statuses: list[int], works: bool, calls: int) -> None:
    server, seen = _ollama(statuses)
    model = OllamaModel(f"http://127.0.0.1:{server.server_address[1]}", "m", timeout=5)
    try:
        if works:
            assert model.chat([], []).text == "oi"
        else:
            with pytest.raises(JarvisError):
                model.chat([], [])
    finally:
        server.shutdown()
        server.server_close()
    assert len(seen) == calls
    # Só as novas tentativas levam o lembrete de formato.
    assert [len(request["messages"]) for request in seen] == [0, 1, 1][:calls]


def test_a_call_written_as_text_is_not_an_answer() -> None:
    raw = 'revisao_anotar{text:<|"|>Hoje foi corrido.<|"|>}'
    server, seen = _ollama([200, 200], (raw, "Descansa, amanhã é outro dia."))
    model = OllamaModel(f"http://127.0.0.1:{server.server_address[1]}", "m", timeout=5)
    try:
        assert model.chat([], []).text == "Descansa, amanhã é outro dia."
    finally:
        server.shutdown()
        server.server_close()
    assert len(seen) == 2


def test_model_remembers_and_knows_what_happened_to_proposals(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="pão")
    model = FakeModel(use(("tarefas_feito", {"id": 1})), say("Espero o ok."), say("De nada."))
    jarvis = Assistant(registry, model)
    jarvis.decide(ctx, jarvis.ask(ctx, "terminei o pão").proposals[0].id, True)
    jarvis.ask(ctx, "valeu")
    replay = model.requests[-1]
    assert [m["role"] for m in replay] == [
        "system", "user", "assistant", "tool", "assistant", "user",
    ]  # fmt: skip
    assert "aprovou" in replay[3]["content"]
    assert all("proposal_id" not in m for m in replay)


@pytest.mark.parametrize(("answer", "left"), [("Sim!", 0), ("não", 1)])
def test_plain_yes_or_no_answers_the_single_card(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch, answer: str, left: int
) -> None:
    dispatch("tarefas", "add", title="pão")
    # Só duas respostas da IA: o "sim" não pode chegar até ela.
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Ok?"))
    jarvis.ask(ctx, "apaga o pão")
    jarvis.ask(ctx, answer)
    assert len(dispatch("tarefas", "listar").data or []) == left


def test_yes_with_two_cards_is_not_guessed(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    for title in ("a", "b"):
        dispatch("tarefas", "add", title=title)
    jarvis = assistant(
        registry,
        use(("tarefas_remover", {"id": 1}), ("tarefas_remover", {"id": 2})),
        say("Ok?"),
        say("Escolha nos cartões."),
    )
    jarvis.ask(ctx, "apaga tudo")
    jarvis.ask(ctx, "sim")
    assert len(dispatch("tarefas", "listar").data or []) == 2


def test_old_proposals_expire(ctx: Context, registry: ModuleRegistry, dispatch: Dispatch) -> None:
    dispatch("tarefas", "add", title="pão")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Ok?"))
    proposal = jarvis.ask(ctx, "apaga o pão").proposals[0]
    later = Context.create(ctx.db, ctx.tz, FIXED_NOW + timedelta(hours=25))
    with pytest.raises(JarvisError):
        jarvis.decide(later, proposal.id, True)
    assert jarvis.history(later)[0].proposals[0].status is ProposalStatus.expired


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Sim", True),
        ("ok!", True),
        ("pode, sim", True),
        ("Não", False),
        ("deixa pra lá", False),
        ("sim, mas muda a data", None),
        ("não sei", None),
        ("", None),
    ],
)
def test_plain_answer(text: str, answer: bool | None) -> None:
    assert plain_answer(text) is answer


def test_amounts_in_text() -> None:
    text = "gastei R$ 1.234,56, 3 mil de aluguel, 20k no carro e 15."
    assert {int(a * 100) for a in amounts_in(text)} == {123456, 300000, 2000000, 1500}


def test_the_value_of_one_installment_was_said() -> None:
    assert amounts_in("tênis de 300 em 3 vezes") >= {Decimal(300), Decimal(100)}
    assert Decimal(8) not in amounts_in("fone em 5x de 40")


@pytest.mark.parametrize(
    ("text", "notes"),
    [
        # Hoje é sexta-feira, 25/12/2026.
        ("sexta", "sexta = 2027-01-01 (a passada foi 2026-12-18)"),
        ("na Segunda-feira", "segunda-feira = 2026-12-28 (a passada foi 2026-12-21)"),
        ("depois de amanhã", "depois de amanhã = 2026-12-27"),
        ("hoje e amanhã", "hoje = 2026-12-25; amanhã = 2026-12-26"),
        ("anteontem", "anteontem = 2026-12-23"),
        ("até 10/01", "10/01 = 2027-01-10 (a passada foi 2026-01-10)"),
        ("em 3/2/2027", "3/2/2027 = 2027-02-03"),
        ("dia 31", "dia 31 = 2026-12-31 (a passada foi 2026-10-31)"),  # novembro não tem 31
        ("dia 25", "dia 25 = 2026-12-25 (a passada foi 2026-11-25)"),
        ("31/02 e 45/99", ""),
        ("gastei 32,50 em 1/2 kg de sextante", ""),
        ("nada aqui", ""),
        ("quinta gastei 60", "quinta = 2026-12-24"),
        ("dia 25 paguei a luz", "dia 25 = 2026-12-25 (a passada foi 2026-11-25)"),
        (
            "gastei 60 e me lembra quinta de abastecer",
            "quinta = 2026-12-31 (a passada foi 2026-12-24)",
        ),
    ],
)
def test_date_notes(text: str, notes: str) -> None:
    assert date_notes(text, datetime(2026, 12, 25, 19, 0)) == notes


@pytest.mark.parametrize(
    ("text", "note"),
    [
        # Agora são 19:00 de 25/12/2026.
        ("às 15h30", "15:30"),
        ("9:30", "21:30"),  # idem
        ("09:30", "09:30"),
        ("às 3", "15:00"),
        ("às 8", "20:00"),  # sem dia: a próxima vez que o relógio marcar 8
        ("8 da noite", "20:00"),
        ("às 9 e meia da manhã", "09:30"),
        ("às 12 da noite", "00:00"),
        ("meio-dia e meia", "12:30"),
        ("daqui a 20 minutos", "2026-12-25 às 19:20"),
        ("daqui a uma hora e meia", "2026-12-25 às 20:30"),
        ("em meia hora", "2026-12-25 às 19:30"),
        ("daqui a 6 horas", "2026-12-26 às 01:00"),
        ("apaga as 3 tarefas", None),
        ("2 horas de reunião", None),
        ("às 25", None),
        ("mercado 212,40 e uber 23,90", None),
    ],
)
def test_clock_notes(text: str, note: str | None) -> None:
    notes = date_notes(text, datetime(2026, 12, 25, 19, 0))
    assert notes == "" if note is None else notes.endswith(f" = {note}")


def test_day_in_the_phrase_changes_how_the_hour_is_read() -> None:
    notes = date_notes("amanhã às 8", datetime(2026, 12, 25, 19, 0))
    assert notes == "amanhã = 2026-12-26; às 8 = 08:00"


def test_time_that_nobody_said_becomes_a_proposal(ctx: Context, registry: ModuleRegistry) -> None:
    def remind(at: str) -> ModelReply:
        return use(("tarefas_add", {"title": "Ligar", "due_date": "2026-11-18", "due_time": at}))

    invented = assistant(registry, remind("09:00"), say("Esperando o ok."))
    turn = invented.ask(ctx, "me lembra amanhã às 8 de ligar")
    assert turn.actions == [] and len(turn.proposals) == 1
    invented.clear(ctx)

    # Sem hora nenhuma na mensagem, a inventada sai e a tarefa fica só com o dia.
    jarvis = assistant(registry, remind("09:00"), say("Anotado."))
    turn = jarvis.ask(ctx, "me lembra amanhã de manhã de ligar")
    assert [a.message for a in turn.actions] == ["Tarefa #1 adicionada: Ligar (amanhã)"]
    jarvis.clear(ctx)

    said = assistant(registry, remind("15:00"), say("Anotado.")).ask(ctx, "amanhã às 3 me lembra")
    assert [a.message for a in said.actions] == ["Tarefa #2 adicionada: Ligar (amanhã às 15:00)"]


def test_reminder_in_the_past_goes_back_to_the_model(
    ctx: Context, registry: ModuleRegistry
) -> None:
    past = {"title": "x", "due_date": "2026-11-17", "due_time": "09:00"}  # agora são 12:00
    turn = assistant(registry, use(("tarefas_add", past)), say("Para amanhã?")).ask(ctx, "hoje 9h")
    assert turn.actions == [] and turn.proposals == [] and turn.reply == "Para amanhã?"


def test_dates_go_to_the_model_but_not_to_the_history(
    ctx: Context, registry: ModuleRegistry
) -> None:
    model = FakeModel(say("O que devo lembrar?"))
    turn = Assistant(registry, model).ask(ctx, "me lembra amanhã")
    assert "amanhã = 2026-11-18" in model.requests[0][-1]["content"]
    assert turn.user_text == "me lembra amanhã"


def test_prompt_uses_the_local_day() -> None:
    from zoneinfo import ZoneInfo

    late = datetime(2026, 11, 18, 1, 0, tzinfo=UTC)  # ainda dia 17 em São Paulo
    prompt = system_prompt(late, ZoneInfo("America/Sao_Paulo"), "Ana")
    assert "- hoje (terça-feira): 2026-11-17" in prompt and "de Ana" in prompt
    assert "- terça-feira: 2026-11-24" in prompt  # "terça", dita numa terça, é a próxima


def test_tools_are_simple_and_skip_unavailable_modules(registry: ModuleRegistry) -> None:
    tools = tool_map(registry)
    assert "tarefas_add" in tools and not any(name.startswith("mac_") for name in tools)
    schema = tool_schema("tarefas_add", tools["tarefas_add"][1])
    parameters = schema["function"]["parameters"]
    assert parameters["required"] == ["title"]
    assert parameters["properties"]["priority"]["enum"] == ["low", "medium", "high"]
    assert "$ref" not in str(schema) and "anyOf" not in str(schema)


# --- Pela API ---


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    model = FakeModel(
        use(("tarefas_add", {"title": "pão"})), say("Anotado."), JarvisError("IA desligada")
    )
    with TestClient(create_app(settings, model=model)) as client:
        client.post("/api/login", json={"password": TEST_PASSWORD})
        yield client


def test_api_conversation(client: TestClient) -> None:
    asked = client.post("/api/assistant", json={"text": "anota pão"}).json()
    assert asked["ok"] and asked["data"]["reply"] == "Anotado."
    state = client.get("/api/assistant").json()["data"]
    assert state["enabled"] and [t["user_text"] for t in state["turns"]] == ["anota pão"]
    failed = client.post("/api/assistant", json={"text": "oi"})
    assert failed.status_code == 400 and failed.json()["message"] == "IA desligada"
    assert client.post("/api/assistant", json={"text": "  "}).status_code == 400
    missing = client.post("/api/assistant/decide", json={"proposal_id": 9, "approve": True})
    assert missing.status_code == 400
    assert client.post("/api/assistant/clear").json()["ok"]
    assert client.get("/api/assistant").json()["data"]["turns"] == []


def test_api_needs_login(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/assistant").status_code == 401
        for path in ("", "/decide", "/clear"):
            assert client.post(f"/api/assistant{path}", json={}).status_code == 401


def test_api_without_model_is_off(settings: Settings, tmp_path: Path) -> None:
    with TestClient(create_app(settings)) as client:
        client.post("/api/login", json={"password": TEST_PASSWORD})
        assert client.get("/api/assistant").json()["data"]["enabled"] is False
        assert client.post("/api/assistant", json={"text": "oi"}).status_code == 400


def test_removing_a_task_that_was_not_mentioned_is_refused(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Ligar para o dentista")
    jarvis = assistant(registry, use(("tarefas_remover", {"id": 1})), say("Não achei."))
    assert jarvis.ask(ctx, "apaga a tarefa de lavar o foguete").proposals == []


def test_money_without_a_subject_is_asked_about(ctx: Context, registry: ModuleRegistry) -> None:
    bare = {"description": "gastei 35", "amount": 35}
    turn = assistant(registry, use(("financas_add", bare)), say("Com o quê?")).ask(ctx, "gastei 35")
    assert turn.actions == [] and turn.proposals == [] and turn.reply == "Com o quê?"


def test_the_model_sees_what_is_open_but_the_history_does_not(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Renovar o passaporte")
    dispatch("rotina", "salvar_habito", name="Leitura", note="HQ")
    dispatch("planejamento", "nova_conta", name="internet", amount=120, day=20)
    model = FakeModel(say("Oi."))
    turn = Assistant(registry, model).ask(ctx, "oi")
    seen = model.requests[0][-1]["content"]
    assert "#1 Renovar o passaporte" in seen and "Leitura (HQ)" in seen
    assert "Internet (R$ 120,00)" in seen
    assert turn.user_text == "oi"


def test_the_wrong_item_is_not_touched(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("agenda", "criar", title="Cinema", date="2026-11-18", start_time="20:00")
    wrong = use(("agenda_editar", {"id": 1, "date": "2026-11-19"}))
    assert assistant(registry, wrong, say("Não achei.")).ask(ctx, "muda o dentista").proposals == []
    right = assistant(registry, wrong, say("Esperando o ok."))
    assert len(right.ask(ctx, "muda o cinema pra quinta").proposals) == 1


@pytest.mark.parametrize("text", ["gasto não especificado", "Gastei R$ 35", "despesa"])
def test_an_empty_description_is_not_recorded(
    ctx: Context, registry: ModuleRegistry, text: str
) -> None:
    call = use(("financas_add", {"description": text, "amount": 35}))
    assert assistant(registry, call, say("Com o quê?")).ask(ctx, "gastei 35").actions == []


def test_silence_gets_one_more_chance_and_never_becomes_done(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Dentista")
    look = use(("agenda_ver", {}))
    fix = use(("tarefas_editar", {"id": 1, "due_date": "2026-11-18"}))
    jarvis = assistant(registry, look, say(""), fix, say("Espero o ok."))
    assert len(jarvis.ask(ctx, "muda o dentista pra amanhã").proposals) == 1
    mute = assistant(registry, look, say(""), say(""))
    assert mute.ask(ctx, "muda o dentista pra amanhã").reply == NOTHING_DONE


def test_moving_a_task_edits_the_one_that_exists(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Ligar para o dentista")
    copy = ("tarefas_add", {"title": "Ligar para o dentista", "due_date": "2030-01-11"})
    edit = ("tarefas_editar", {"id": 1, "due_date": "2030-01-11"})
    jarvis = assistant(
        registry, use(copy), use(("tarefas_feito", {"id": 1})), use(edit), say("Falta o seu ok.")
    )
    turn = jarvis.ask(ctx, "muda o dentista pra amanhã")
    assert not turn.actions
    assert [p.action for p in turn.proposals] == ["editar"]


def test_passing_by_a_place_is_a_task(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("tarefas", "add", title="Ir ao mercado")
    new = use(("tarefas_add", {"title": "Passar no mercado"}))
    assert assistant(registry, new, say("Anotei.")).ask(ctx, "passar no mercado amanhã").actions


def test_a_day_left_out_is_remembered(ctx: Context, registry: ModuleRegistry) -> None:
    def lesson(day: str) -> tuple[str, dict[str, Any]]:
        return "agenda_criar", {"title": "Cálculo", "date": day, "weekly": True}

    model = FakeModel(
        use(lesson("2030-01-14")), say("Pronto."), use(lesson("2030-01-16")), say("Marquei.")
    )
    turn = Assistant(registry, model).ask(ctx, "tenho cálculo toda segunda e quarta")
    assert len(turn.actions) == 2 and turn.reply == "Marquei."
    assert "quarta" in model.requests[2][-1]["content"]


def test_approving_the_card_creates_the_habit(ctx: Context, registry: ModuleRegistry) -> None:
    new = ("rotina_novo_habito", {"name": "Correr", "per_week": 2})
    jarvis = assistant(registry, use(new), say("Falta o seu ok."))
    [card] = jarvis.ask(ctx, "quero começar a correr 2x por semana").proposals
    jarvis.decide(ctx, card.id, True)
    decided = ConversationStore(ctx.db).recent(1)[0].proposals[0]
    assert decided.status is ProposalStatus.done, decided.result


def test_one_card_for_each_new_habit(ctx: Context, registry: ModuleRegistry) -> None:
    def new(**more: Any) -> tuple[str, dict[str, Any]]:
        return "rotina_novo_habito", {"name": "Corrida", **more}

    jarvis = assistant(registry, use(new(per_week=3)), use(new()), use(new(unit="check")), say("."))
    cards = jarvis.ask(ctx, "quero correr").proposals
    waiting = [card for card in cards if card.status is ProposalStatus.pending]
    assert len(waiting) == 1
    assert not any("semana" in change for card in cards for change in card.changes)


def test_an_uncited_habit_is_asked_about_first(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("rotina", "salvar_habito", name="Academia")
    wrong = use(("rotina_registrar", {"habit": "Academia"}))
    given_up = assistant(registry, wrong, say("Quer criar o hábito Corrida?"))
    assert not given_up.ask(ctx, "corri 5km").proposals
    sure = assistant(registry, wrong, wrong, say("Falta o seu ok."))
    assert len(sure.ask(ctx, "corri 5km").proposals) == 1


def test_a_percent_on_the_card_is_not_money(ctx: Context, registry: ModuleRegistry) -> None:
    salary = {"gross": 8000, "weekly_hours": 40, "pension_percent": 5.5, "other": 150}
    jarvis = assistant(registry, use(("salario_definir", salary)), say("Espero seu ok."))
    changes = jarvis.ask(ctx, "meu bruto é 8 mil, 40 horas, 5,5% de previdência").proposals[0]
    assert "Previdência privada, % do bruto: 5,5%" in changes.changes
    assert "Outros descontos por mês: R$ 150,00" in changes.changes
    assert describe_changes(CdiArgs.model_validate({"rate": 14.9})) == ["CDI por ano: 14,9%"]
    edit = EditInvestmentArgs.model_validate({"id": 1, "name": "CDB", "rate": 110})
    assert "Taxa: 110%" in describe_changes(edit)


def test_says_why_nothing_was_done(ctx: Context, registry: ModuleRegistry) -> None:
    hours = use(("salario_mes", {"worked": 172}))
    claim = say("Pronto, anotei as horas.")
    turn = assistant(registry, hours, claim, claim).ask(ctx, "fiz 172 horas em dezembro")
    assert turn.reply.startswith("Não fiz: nada mudou. Falta o salário bruto.")
    assert turn.proposals == []


def test_an_edit_without_changes_never_becomes_a_card(
    ctx: Context, registry: ModuleRegistry, dispatch: Dispatch
) -> None:
    dispatch("financas", "add", amount=80, description="Cinema", category="lazer")
    empty, right = {"id": 1}, {"id": 1, "amount": 90}
    jarvis = assistant(
        registry,
        use(("financas_editar", empty)),
        use(("financas_editar", right)),
        say("Espero seu ok."),
    )
    turn = jarvis.ask(ctx, "o cinema foi 90, não 80")
    assert [p.changes for p in turn.proposals] == [["Valor: R$ 90,00"]]


@pytest.mark.parametrize(
    ("said", "wrong"),
    [
        ("hoje tem aula", True),
        ("faltei no inglês hoje", False),
        ("não consegui ir na aula hoje", False),
        ("perdi a aula de hoje", False),
    ],
)
def test_having_class_is_not_missing_it(said: str, wrong: bool) -> None:
    args = AbsenceArgs(title="inglês", date=date(2026, 11, 17))
    assert ("rotina_modo" in (mistake_in(args, FIXED_NOW, said) or "")) is wrong


def test_a_spoken_question_asks_for_a_short_answer(ctx: Context, registry: ModuleRegistry) -> None:
    model = FakeModel(say("Oi."), say("Oi."))
    jarvis = Assistant(registry, model)
    jarvis.ask(ctx, "oi", spoken=True)
    jarvis.ask(ctx, "oi de novo")
    first, second = ([str(m["content"]) for m in request] for request in model.requests)
    assert "lida em voz alta" in first[-1]
    assert not any("lida em voz alta" in text for text in second)  # nem na conversa que ela relê
