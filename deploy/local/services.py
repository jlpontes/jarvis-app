"""Os serviços do Jarvis instalado, com os mesmos nomes no Mac (launchd) e no Windows (tarefas)."""

import subprocess
import sys
from pathlib import Path

HOME = Path.home() / ".jarvis-app"
ENV_FILE = HOME / "production.env"
_DEPLOY = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == "win32"
JARVIS = HOME / "bin" / ("jarvis.cmd" if WINDOWS else "jarvis")
_INSTALL = r"deploy\windows\jarvis.cmd instalar" if WINDOWS else "make install"


def require_installed() -> None:
    if not ENV_FILE.is_file():
        sys.exit(f"O Jarvis ainda não está instalado. Rode: {_INSTALL}")


def _run(name: str) -> bool:
    if WINDOWS:
        script = str(_DEPLOY / "windows" / "tarefas.ps1")
        shell = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, name]
    else:
        shell = [sys.executable, str(_DEPLOY / "mac" / "launch_agents.py"), name]
    return subprocess.run(shell, check=False).returncode == 0


def stop_all() -> None:
    if not _run("stop"):
        sys.exit("Não consegui parar o Jarvis. Nada mudou.")


def start_all() -> None:
    if not _run("start"):
        print("O Jarvis não voltou sozinho. Veja o runbook.", file=sys.stderr)


def restart() -> None:
    if not _run("restart"):
        sys.exit("O Jarvis não reiniciou. Veja o runbook.")


def run_backup() -> bool:
    """Roda agora o serviço de backup, com as mesmas permissões que ele tem sozinho."""
    return _run("backup")
