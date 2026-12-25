"""Os módulos do Jarvis. `build_registry()` é o único lugar que lista todos eles."""

from pathlib import Path

from jarvis.core.registry import ModuleRegistry
from jarvis.modules.finance.module import FinanceModule
from jarvis.modules.mac.module import MacModule
from jarvis.modules.tasks.module import TasksModule


def build_registry(mac_bin: Path | None = None) -> ModuleRegistry:
    registry = ModuleRegistry()
    registry.add(TasksModule())
    registry.add(FinanceModule())
    registry.add(MacModule(mac_bin))
    return registry
