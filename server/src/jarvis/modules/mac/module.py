"""Módulo "mac": repassa o pedido ao jarvis-mac (C++), que é quem mexe no computador.

O mesmo Command → Response viaja em JSON pela entrada e saída padrão do programa.
"""

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from pydantic import BaseModel, TypeAdapter

from jarvis.core.command import Response
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.modules.mac.models import (
    Battery,
    NoArgs,
    NotifyArgs,
    OpenAppArgs,
    OpenedApp,
    Volume,
    VolumeArgs,
)

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10


class MacModule(Module):
    name = "mac"

    def __init__(self, bin_path: Path | None = None, notifier_app: Path | None = None) -> None:
        self._bin = bin_path
        self._notifier = notifier_app

    def available(self) -> bool:
        return self._bin is not None and self._bin.is_file()

    def _env(self) -> dict[str, str]:
        """O jarvis-mac só mostra avisos se souber onde está o mini-app."""
        if self._notifier is None or not self._notifier.is_dir():
            return dict(os.environ)
        return {**os.environ, "JARVIS_NOTIFIER_APP": str(self._notifier)}

    def notify(self, title: str, text: str) -> None:
        """Mostra um aviso na tela. Não é uma ação: só o módulo de avisos usa."""
        self._call("avisar", NotifyArgs(title=title, text=text), type(None))

    def _call[T](self, action: str, args: BaseModel, result: type[T]) -> Response[T]:
        if self._bin is None or not self.available():
            raise JarvisError("As mãos no Mac não estão instaladas. Veja docs/runbook.md.")
        command = {
            "module": self.name,
            "action": action,
            "args": args.model_dump(mode="json", exclude_none=True),
        }
        try:
            done = subprocess.run(
                [self._bin],
                input=json.dumps(command),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
                env=self._env(),
            )
            body: dict[str, Any] = json.loads(done.stdout)
            ok, message, data = bool(body["ok"]), str(body["message"]), body["data"]
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
            log.warning("jarvis-mac falhou em %s: %r", action, exc)
            raise JarvisError("As mãos no Mac não responderam. Tente de novo.") from exc
        if not ok:
            raise JarvisError(message)
        return Response.success(message, TypeAdapter(result).validate_python(data))

    @action(
        "abrir",
        "Abre um aplicativo no Mac (só os permitidos)",
        args=OpenAppArgs,
        result=OpenedApp,
        text_arg="app",
        needs_ok=False,
    )
    def abrir(self, ctx: Context, args: OpenAppArgs) -> Response[OpenedApp]:
        return self._call("abrir", args, OpenedApp)

    @action(
        "apps",
        "Lista os aplicativos do Mac que podem ser abertos",
        args=NoArgs,
        result=list[str],
        needs_ok=False,
        reads=True,
    )
    def apps(self, ctx: Context, args: NoArgs) -> Response[list[str]]:
        return self._call("apps", args, list[str])

    @action(
        "volume",
        "Mostra o volume do Mac, ou muda se receber level (0 a 100) ou muted",
        args=VolumeArgs,
        result=Volume,
        text_arg="level",
        needs_ok=False,
    )
    def volume(self, ctx: Context, args: VolumeArgs) -> Response[Volume]:
        return self._call("volume", args, Volume)

    @action(
        "bateria",
        "Mostra a carga da bateria do Mac",
        args=NoArgs,
        result=Battery,
        needs_ok=False,
        reads=True,
    )
    def bateria(self, ctx: Context, args: NoArgs) -> Response[Battery]:
        return self._call("bateria", args, Battery)
