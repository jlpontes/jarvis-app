"""Módulo "entrada": uma pasta só do Jarvis. O que cai nela é reconhecido.

Uma fatura espera a conferência da pessoa. O backup do GymApp entra sozinho: trazer de novo não
repete nada. O Jarvis nunca apaga um arquivo: só o guarda numa subpasta.
"""

import base64
import binascii
import json
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from jarvis.core.command import Command, Response
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.pdf import PdfLocked, first_page, is_pdf, unlock
from jarvis.modules.cards.models import MAX_FILE
from jarvis.modules.inbox.kinds import kind_of
from jarvis.modules.inbox.models import (
    Document,
    DocumentArgs,
    DocumentKind,
    FileArgs,
    InboxContent,
    InboxFile,
    NoArgs,
)
from jarvis.modules.suggestions.offers import Offer

log = logging.getLogger(__name__)

type Dispatch = Callable[[Command, Context], Response[Any]]

READ = "Lidos"
UNKNOWN = "Não reconhecidos"
STATEMENTS = {".csv", ".xlsx", ".ofx", ".pdf"}
MAX_BACKUP = 50_000_000  # bytes
SETTLED = 5  # segundos sem mudar: o arquivo já terminou de ser copiado


def _page(path: Path) -> str:
    """Uma planilha é fatura ou extrato; um PDF pode ser também holerite ou comprovante."""
    return "arquivo" if path.suffix.lower() == ".pdf" else "faturas"


class InboxModule(Module):
    name = "entrada"

    def __init__(self, folder: Path | None, dispatch: Dispatch) -> None:
        self._folder = folder
        self._dispatch = dispatch

    def _waiting(self, ctx: Context, suffixes: set[str], limit: int) -> list[Path]:
        """Arquivos comuns e completos, do mais antigo para o mais novo."""
        if self._folder is None or not self._folder.is_dir():
            return []
        found: list[tuple[float, Path]] = []
        for path in self._folder.iterdir():
            if path.name.startswith(".") or path.suffix.lower() not in suffixes:
                continue
            if path.is_symlink() or not path.is_file():
                continue
            info = path.stat()
            if 0 < info.st_size <= limit and ctx.now.timestamp() - info.st_mtime >= SETTLED:
                found.append((info.st_mtime, path))
        return [path for _, path in sorted(found)]

    def _find(self, ctx: Context, name: str) -> Path:
        # Só o que está na lista: um nome com "../" nunca casa.
        waiting = self._waiting(ctx, STATEMENTS, MAX_FILE)
        found = next((p for p in waiting if p.name == name), None)
        if found is None:
            raise JarvisError(f"“{name}” não está mais na pasta de entrada.")
        return found

    @staticmethod
    def _put_away(path: Path, where: str) -> None:
        folder = path.parent / where
        folder.mkdir(exist_ok=True)
        target, count = folder / path.name, 1
        while target.exists():
            count += 1
            target = folder / f"{path.stem} ({count}){path.suffix}"
        path.rename(target)

    @action(
        "listar",
        "Faturas e extratos que esperam conferência na pasta de entrada",
        args=NoArgs,
        result=list[InboxFile],
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def listar(self, ctx: Context, args: NoArgs) -> Response[list[InboxFile]]:
        files = self._files(ctx)
        return Response.success("\n".join(f.name for f in files) or "Nada na entrada.", files)

    def _files(self, ctx: Context) -> list[InboxFile]:
        return [
            InboxFile(
                name=path.name,
                size_bytes=path.stat().st_size,
                arrived_at=datetime.fromtimestamp(path.stat().st_mtime, UTC),
            )
            for path in self._waiting(ctx, STATEMENTS, MAX_FILE)
        ]

    @action(
        "abrir",
        "Lê um arquivo da pasta de entrada, sem mudar nada",
        args=FileArgs,
        result=InboxContent,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def abrir(self, ctx: Context, args: FileArgs) -> Response[InboxContent]:
        path = self._find(ctx, args.name)
        content = base64.b64encode(path.read_bytes()).decode()
        return Response.success(path.name, InboxContent(name=path.name, content=content))

    @action(
        "guardar",
        "Tira um arquivo da entrada e o guarda na pasta Lidos",
        args=FileArgs,
        result=list[InboxFile],
        for_ai=False,
    )
    def guardar(self, ctx: Context, args: FileArgs) -> Response[list[InboxFile]]:
        self._put_away(self._find(ctx, args.name), READ)
        return Response.success("Arquivo guardado em Lidos.", self._files(ctx))

    @action(
        "reconhecer",
        "Abre um PDF, com a senha se tiver, e diz se é holerite, fatura, extrato ou comprovante",
        args=DocumentArgs,
        result=Document,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def reconhecer(self, ctx: Context, args: DocumentArgs) -> Response[Document]:
        try:
            data = base64.b64decode(args.content, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise JarvisError("O arquivo chegou incompleto. Tente de novo.") from exc
        if not is_pdf(data):
            raise JarvisError("Este arquivo não é um PDF.")
        try:
            data = unlock(data, args.password)
        except PdfLocked as exc:
            if args.password:
                raise
            locked = Document(kind=DocumentKind.locked, content="", page="")
            return Response.success(exc.message, locked)
        found = Document(
            kind=kind_of(data),
            content=base64.b64encode(data).decode(),
            page=base64.b64encode(first_page(data)).decode(),
        )
        return Response.success(f"Reconhecido: {found.kind.value}.", found)

    def collect(self, ctx: Context) -> None:
        """Traz sozinho os backups do GymApp. Roda em segundo plano."""
        for path in self._waiting(ctx, {".json"}, MAX_BACKUP):
            try:
                backup = json.loads(path.read_bytes())
            except ValueError:
                backup = None
            except OSError as exc:  # sem permissão, ou sumiu: os outros não esperam por ele
                log.warning("Entrada: não consegui ler %s: %r", path.name, exc)
                continue
            if isinstance(backup, dict):
                command = Command(module="treino", action="importar", args={"backup": backup})
                response = self._dispatch(command, ctx)
                log.info("Entrada: %s: %s", path.name, response.message)
                if response.is_internal_error:
                    continue  # defeito nosso: o arquivo espera ali
                self._put_away(path, READ if response.ok else UNKNOWN)
            else:
                self._put_away(path, UNKNOWN)

    def offers(self, ctx: Context) -> Iterator[Offer]:
        for path in self._waiting(ctx, STATEMENTS, MAX_FILE):
            yield Offer(
                key=f"inbox:{path.name}:{path.stat().st_size}",
                title=f"Chegou “{path.name}”",
                detail="Está na pasta Jarvis-entrada. Conferir antes de gravar?",
                accept="Conferir",
                link=f"/{_page(path)}?entrada={quote(path.name)}",
            )
