"""Os módulos do Jarvis. `build_registry()` é o único lugar que lista todos eles."""

from collections.abc import Mapping
from pathlib import Path

from pydantic import SecretStr

from jarvis.core.embedder import Embedder
from jarvis.core.registry import ModuleRegistry
from jarvis.modules.accounts.module import AccountsModule
from jarvis.modules.accounts.repository import AccountsRepository
from jarvis.modules.activity.module import ActivityModule
from jarvis.modules.agenda.module import AgendaModule
from jarvis.modules.cards.module import CardsModule
from jarvis.modules.cards.repository import CardsRepository
from jarvis.modules.dayplan.module import DayPlanModule
from jarvis.modules.evolution.module import EvolutionModule
from jarvis.modules.finance.module import FinanceModule
from jarvis.modules.focus.module import FocusModule
from jarvis.modules.goals.module import GoalsModule
from jarvis.modules.inbox.module import InboxModule
from jarvis.modules.investments.module import InvestmentsModule
from jarvis.modules.learning.module import LearningModule
from jarvis.modules.mac.module import MacModule
from jarvis.modules.memory.module import MemoryModule
from jarvis.modules.month.module import MonthModule, month_closed
from jarvis.modules.notices.module import NoticesModule
from jarvis.modules.outlook.module import OutlookModule
from jarvis.modules.payroll.module import PayrollModule
from jarvis.modules.planning.module import PlanningModule
from jarvis.modules.review.module import ReviewModule
from jarvis.modules.routine.module import RoutineModule
from jarvis.modules.screen.module import ScreenModule
from jarvis.modules.search.module import SearchModule
from jarvis.modules.setup.module import SetupModule
from jarvis.modules.suggestions.module import SuggestionsModule
from jarvis.modules.tasks.module import TasksModule
from jarvis.modules.training.module import TrainingModule


def build_registry(
    mac_bin: Path | None = None,
    notifier_app: Path | None = None,
    calendars: Mapping[str, SecretStr] | None = None,
    inbox: Path | None = None,
    embedder: Embedder | None = None,
) -> ModuleRegistry:
    registry = ModuleRegistry()
    registry.add(TasksModule())
    routine = RoutineModule()
    registry.add(AgendaModule(calendars, changed=routine.agenda_changed))
    registry.add(
        FinanceModule(
            linked=[
                lambda ctx: CardsRepository(ctx.db).attached(),
                lambda ctx: AccountsRepository(ctx.db).attached(),
            ]
        )
    )
    registry.add(PlanningModule())
    registry.add(CardsModule())
    registry.add(AccountsModule())
    registry.add(InvestmentsModule())
    registry.add(PayrollModule())
    registry.add(LearningModule())
    registry.add(MemoryModule())
    registry.add(routine)
    focus = FocusModule(registry.dispatch)
    registry.add(focus)
    registry.add(GoalsModule(registry.dispatch))
    registry.add(EvolutionModule())
    registry.add(ReviewModule())
    registry.add(TrainingModule())
    registry.add(DayPlanModule(registry.dispatch))
    registry.add(OutlookModule())
    registry.add(SearchModule(embedder))
    entrance = InboxModule(inbox, registry.dispatch)
    registry.add(entrance)
    registry.add(MonthModule())
    registry.add(SuggestionsModule(registry.dispatch, [entrance.offers, month_closed]))
    registry.add(SetupModule(registry.dispatch))
    registry.add(ActivityModule())
    registry.add(ScreenModule())
    mac = MacModule(mac_bin, notifier_app)
    registry.add(NoticesModule(mac.notify, [focus.notices, routine.notices]))
    registry.add(mac)
    return registry
