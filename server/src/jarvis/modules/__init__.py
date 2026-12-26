"""Os módulos do Jarvis. `build_registry()` é o único lugar que lista todos eles."""

from pathlib import Path

from jarvis.core.registry import ModuleRegistry
from jarvis.modules.finance.module import FinanceModule
from jarvis.modules.learning.module import LearningModule
from jarvis.modules.mac.module import MacModule
from jarvis.modules.notices.module import NoticesModule
from jarvis.modules.planning.module import PlanningModule
from jarvis.modules.review.module import ReviewModule
from jarvis.modules.routine.module import RoutineModule
from jarvis.modules.tasks.module import TasksModule
from jarvis.modules.training.module import TrainingModule


def build_registry(mac_bin: Path | None = None, notifier_app: Path | None = None) -> ModuleRegistry:
    registry = ModuleRegistry()
    registry.add(TasksModule())
    registry.add(FinanceModule())
    registry.add(PlanningModule())
    registry.add(LearningModule())
    registry.add(RoutineModule())
    registry.add(ReviewModule())
    registry.add(TrainingModule())
    mac = MacModule(mac_bin, notifier_app)
    registry.add(NoticesModule(mac.notify))
    registry.add(mac)
    return registry
