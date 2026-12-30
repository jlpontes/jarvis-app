"""Liga e desliga os serviços do Jarvis no launchd, o iniciador de programas do macOS.

    launch_agents.py install PORTA | uninstall | restart | stop | start | backup

- br.jarvis.app: a API com o app web, só em 127.0.0.1. Volta sozinha se cair.
- br.jarvis.backup: confere a cada hora se já existe o backup de hoje.
"""

import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HOME = Path.home()
ROOT = HOME / ".jarvis-app"
LOGS = HOME / "Library" / "Logs" / "Jarvis"
AGENTS = HOME / "Library" / "LaunchAgents"
DOMAIN = f"gui/{os.getuid()}"
APP, BACKUP = "br.jarvis.app", "br.jarvis.backup"


def _agent(label: str, arguments: list[str], log: str, **extra: Any) -> dict[str, Any]:
    return {
        "Label": label,
        "ProgramArguments": arguments,
        "EnvironmentVariables": {"JARVIS_ENV_FILE": str(ROOT / "production.env")},
        "WorkingDirectory": str(ROOT),
        "StandardOutPath": str(LOGS / log),
        "StandardErrorPath": str(LOGS / log),
        "Umask": 0o077,
        "RunAtLoad": True,
        **extra,
    }


def _agents(port: int) -> dict[str, dict[str, Any]]:
    bin_dir = ROOT / "app" / "venv" / "bin"
    serve = [str(bin_dir / "uvicorn"), "jarvis.api.main:app", "--host", "127.0.0.1"]
    return {
        APP: _agent(APP, [*serve, "--port", str(port)], "jarvis.log", KeepAlive=True),
        BACKUP: _agent(
            BACKUP,
            [str(ROOT / "bin" / "jarvis"), "backup", "--daily"],
            "backup.log",
            StartInterval=3600,
        ),
    }


def _launchctl(*args: str) -> int:
    return subprocess.run(["/bin/launchctl", *args], capture_output=True, check=False).returncode


def _stop(label: str) -> None:
    _launchctl("bootout", f"{DOMAIN}/{label}")
    for _ in range(50):  # o bootout volta antes de o processo terminar
        if _launchctl("print", f"{DOMAIN}/{label}") != 0:
            return
        time.sleep(0.1)


def _start(label: str) -> None:
    if _launchctl("bootstrap", DOMAIN, str(AGENTS / f"{label}.plist")) != 0:
        sys.exit(f"O macOS recusou o serviço {label}. Tente de novo ou veja o runbook.")


def install(port: int) -> None:
    AGENTS.mkdir(parents=True, exist_ok=True)
    for label, content in _agents(port).items():
        _stop(label)
        (AGENTS / f"{label}.plist").write_bytes(plistlib.dumps(content))
        _start(label)


def stop_all() -> None:
    for label in (APP, BACKUP):
        _stop(label)


def start_all() -> None:
    for label in (APP, BACKUP):
        _start(label)


def run_backup() -> bool:
    """Roda agora o serviço de backup, com as mesmas permissões que ele tem sozinho."""
    return _launchctl("kickstart", f"{DOMAIN}/{BACKUP}") == 0


def uninstall() -> None:
    for label in (APP, BACKUP):
        _stop(label)
        (AGENTS / f"{label}.plist").unlink(missing_ok=True)
    print(f"Serviços desligados. Seus dados continuam em {ROOT}.")


def main() -> None:
    match sys.argv[1:]:
        case ["install", port]:
            install(int(port))
        case ["uninstall"]:
            uninstall()
        case ["restart"]:
            if _launchctl("kickstart", "-k", f"{DOMAIN}/{APP}") != 0:
                sys.exit("O Jarvis não está instalado. Rode: make install")
        case ["stop"]:
            stop_all()
        case ["start"]:
            start_all()
        case ["backup"]:
            sys.exit(0 if run_backup() else 1)
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
