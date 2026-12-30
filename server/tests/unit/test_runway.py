"""Por quantos meses o dinheiro dura: o número vem da conta do Jarvis, nunca da cabeça da IA."""

import pytest

from jarvis.assistant.guards import invented_runway
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.module import Context
from jarvis.core.registry import ModuleRegistry
from tests.conftest import FIXED_NOW, Dispatch
from tests.unit.test_assistant import FakeModel, say, use

ASKED = "por quantos meses eu consigo viver com o que tenho guardado?"
TOLD = "Liberdade: R$ 8.000,00 guardados pagam 4,2 meses de vida. Meta: 12 meses."


@pytest.fixture
def ctx(db: Database, registry: ModuleRegistry, settings: Settings, dispatch: Dispatch) -> Context:
    ConversationStore.init(db)
    saved = {"reserve": 8000, "monthly_cost": 2000, "goal_months": 12}
    assert dispatch("planejamento", "atualizar_liberdade", **saved).ok
    return Context.create(db, settings.zone, FIXED_NOW)


@pytest.mark.parametrize(
    ("said", "reply", "heard", "invented"),
    [
        (ASKED, "Você consegue viver por 11 meses.", "2026-12: saldo R$ 4.620,00", True),
        (ASKED, "Uns dez meses.", TOLD, True),
        (ASKED, "Cerca de 4 anos.", TOLD, True),
        (ASKED, "Uns 4 meses. A sua meta é 12 meses.", TOLD, False),
        (ASKED, "Quase 5 meses.", TOLD, False),
        (ASKED, "Quanto custa um mês seu?", "", False),
        ("quanto tempo dura a minha reserva?", "Uns 10 meses.", "", True),
        ("até quando vai meu dinheiro?", "Dura 2 anos.", "", True),
        ("em quantos meses vou ter 5 mil guardados?", "Em 10 meses.", "faltam 10 meses", False),
        ("quantos meses tem o curso?", "São 6 meses.", "", False),
    ],
)
def test_what_is_an_invented_runway(said: str, reply: str, heard: str, invented: bool) -> None:
    assert invented_runway(reply, said, [heard]) is invented


def test_the_number_is_sent_back_to_the_real_account(
    ctx: Context, registry: ModuleRegistry
) -> None:
    look = use(("planejamento_panorama", {}))
    model = FakeModel(say("Você consegue viver por 13 meses."), look, say("Por uns 4 meses."))
    turn = Assistant(registry, model).ask(ctx, ASKED)
    assert turn.reply == "Por uns 4 meses."
    assert "Chame planejamento_panorama" in str(model.requests[1][-1]["content"])


def test_when_the_model_insists_jarvis_does_the_math(
    ctx: Context, registry: ModuleRegistry
) -> None:
    look = use(("financas_resumo", {}))
    model = FakeModel(look, say("Por uns 13 meses."), say("São 13 meses."))
    reply = Assistant(registry, model).ask(ctx, ASKED).reply
    assert "R$ 8.000,00 guardados pagam 4,0 meses" in reply and "13" not in reply
