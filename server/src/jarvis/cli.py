"""CLI do Jarvis: um cliente fino do mesmo registry que a API usa.

jarvis help
jarvis tarefas add Comprar pão --due-date 2026-11-20 --priority alta
jarvis tarefas listar todas
jarvis tarefas feito #3
jarvis import-cpp-tasks [--from CAMINHO]
jarvis backup [--keep 14] [--daily]
jarvis backup --copia PASTA
jarvis restore ARQUIVO
"""

import argparse
import getpass
import sys
from collections.abc import Sequence
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, TextIO, get_args

from pydantic.fields import FieldInfo

from jarvis.core import backup as backups
from jarvis.core.activity import Source
from jarvis.core.command import Command
from jarvis.core.config import Settings, get_settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import ActionInfo, Context
from jarvis.core.registry import ModuleRegistry
from jarvis.core.sealed import check_passphrase
from jarvis.modules import build_registry
from jarvis.modules.tasks.cpp_import import import_cpp_tasks

USAGE = "Uso: jarvis <modulo> <acao> [texto...] [--campo valor]"


def _flag(field: str) -> str:
    return "--" + field.replace("_", "-")


def _enum_in(annotation: Any) -> type[Enum] | None:
    """Acha um Enum dentro de tipos como `Priority | None` ou `Annotated[Priority, ...]`."""
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return annotation
    for inner in get_args(annotation):
        found = _enum_in(inner)
        if found is not None:
            return found
    return None


def _field_hint(name: str, field: FieldInfo) -> str:
    enum = _enum_in(field.annotation)
    choices = " (" + "|".join(str(m.value) for m in enum) + ")" if enum else ""
    return f"{_flag(name)}{choices}"


def _text_label(info: ActionInfo) -> str:
    if info.text_arg is None:
        return ""
    title = info.args.model_fields[info.text_arg].title or info.text_arg
    return f" <{title.lower()}>"


def format_help(registry: ModuleRegistry) -> str:
    """O help sai do registry, como o print_help do C++, agora com os campos de cada ação."""
    lines = [USAGE, "", "Módulos disponíveis:"]
    for module in registry.list():
        lines += ["", f"  {module.name}"]
        for info in module.actions():
            lines.append(f"    {info.name}{_text_label(info)} - {info.description}")
            flags = [
                _field_hint(name, field)
                for name, field in info.args.model_fields.items()
                if name != info.text_arg
            ]
            if flags:
                lines.append(f"        opções: {', '.join(flags)}")
    lines += [
        "",
        "Outros comandos:",
        "  import-cpp-tasks [--from CAMINHO] - copia as tarefas do Jarvis em C++ (só leitura)",
        "  backup [--keep 14] [--daily] - grava um backup do banco (--daily: um por dia)",
        "  backup --copia PASTA - grava uma cópia cifrada, para guardar fora daqui",
        "  restore ARQUIVO - troca o banco pelo backup (guarda o atual antes; pare a API)",
        "",
        'Use "" para apagar um campo, ex.: jarvis tarefas editar 3 --due-date ""',
    ]
    return "\n".join(lines)


def parse_action_args(info: ActionInfo, words: Sequence[str]) -> dict[str, Any]:
    """Transforma `Comprar pão --due-date 2026-11-20` em {"title": ..., "due_date": ...}.

    Os valores seguem como texto: quem valida e converte é o modelo Pydantic da ação.
    """
    fields = info.args.model_fields
    flags = {_flag(name): name for name in fields}
    args: dict[str, Any] = {}
    text: list[str] = []
    i = 0
    while i < len(words):
        word = words[i]
        if word.startswith("--") and word != "--":
            name = flags.get(word)
            if name is None:
                raise JarvisError(f"Opção desconhecida: {word}. Veja: jarvis help")
            if i + 1 >= len(words):
                raise JarvisError(f"Falta o valor de {word}.")
            value = words[i + 1]
            args[name] = None if value == "" else value
            i += 2
            continue
        text.append(word)
        i += 1
    if text:
        if info.text_arg is None:
            raise JarvisError(f"A ação {info.name} não recebe texto livre. Veja: jarvis help")
        args[info.text_arg] = " ".join(text)
    return args


def _run_import(settings: Settings, argv: Sequence[str], out: TextIO) -> int:
    parser = argparse.ArgumentParser(prog="jarvis import-cpp-tasks")
    parser.add_argument("--from", dest="source", type=Path, default=settings.cpp_db_path)
    options = parser.parse_args(argv)
    with Database.open(settings.db_path) as db:
        build_registry().init_all(db)
        result = import_cpp_tasks(options.source, db, settings.zone)
    if result.found == 0:
        print("Nenhuma tarefa para importar no banco do Jarvis C++.", file=out)
    else:
        imported, skipped = result.imported, result.skipped
        print(f"{imported} tarefa(s) importada(s); {skipped} já importada(s) antes.", file=out)
    return 0


def _new_passphrase() -> str:
    print(
        "Escolha a senha da cópia. Sem ela, ninguém abre o arquivo, nem você: guarde-a num "
        "gerenciador de senhas.",
        file=sys.stderr,
    )
    passphrase = getpass.getpass("Senha da cópia: ")
    check_passphrase(passphrase)
    if getpass.getpass("Repita: ") != passphrase:
        raise JarvisError("As senhas não são iguais. Nada foi gravado.")
    return passphrase


def _daily_copy(settings: Settings, now: datetime, keep: int, out: TextIO) -> None:
    """A cópia cifrada do dia, se a pessoa configurou uma pasta. Tenta de novo a cada hora."""
    if settings.copy_dir is None or settings.copy_password is None:
        return
    if backups.has_backup_for(settings.copy_dir, now.date(), backups.SEALED_SUFFIX):
        return
    result = backups.save_sealed(
        settings.db_path, settings.copy_dir, settings.copy_password.get_secret_value(), now, keep
    )
    print(f"Cópia cifrada gravada: {result.path}", file=out)


def _run_backup(settings: Settings, argv: Sequence[str], out: TextIO) -> int:
    parser = argparse.ArgumentParser(prog="jarvis backup")
    parser.add_argument("--keep", type=int, default=backups.DEFAULT_KEEP)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--daily", action="store_true")
    mode.add_argument("--copia", type=Path, metavar="PASTA")
    options = parser.parse_args(argv)
    now = datetime.now(settings.zone)
    if options.copia is not None:
        folder: Path = options.copia.expanduser()
        saved = backups.save_sealed(settings.db_path, folder, _new_passphrase(), now, options.keep)
        print(f"Cópia cifrada gravada: {saved.path}", file=out)
        return 0
    target = settings.backups_path
    if options.daily and backups.has_backup_for(target, now.date()):
        print("Backup de hoje já existe; nada a fazer.", file=out)
    else:
        result = backups.backup(settings.db_path, target, now, keep=options.keep)
        print(f"Backup gravado: {result.path}", file=out)
        for old in result.removed:
            print(f"Backup antigo removido: {old.name}", file=out)
    if options.daily:
        _daily_copy(settings, now, options.keep, out)
    return 0


def _run_restore(settings: Settings, argv: Sequence[str], out: TextIO) -> int:
    parser = argparse.ArgumentParser(prog="jarvis restore")
    parser.add_argument("source", type=Path)
    options = parser.parse_args(argv)
    source: Path = options.source.expanduser()
    target, now = settings.backups_path, datetime.now(settings.zone)
    if backups.is_sealed(source):
        passphrase = getpass.getpass("Senha da cópia: ")
        safety = backups.restore_sealed(source, passphrase, settings.db_path, target, now)
    else:
        safety = backups.restore(source, settings.db_path, target, now)
    if safety is not None:
        print(f"Banco anterior guardado em: {safety}", file=out)
    print(f"Banco restaurado a partir de {source.name}.", file=out)
    return 0


def main(
    argv: Sequence[str] | None = None, out: TextIO = sys.stdout, err: TextIO = sys.stderr
) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    settings = get_settings()
    registry = build_registry(
        settings.mac_bin, settings.notifier_app, settings.calendar_feeds, settings.inbox_path
    )

    if not argv or argv[0] in {"help", "-h", "--help"}:
        print(format_help(registry), file=out)
        return 0 if argv else 1

    try:
        if argv[0] == "import-cpp-tasks":
            return _run_import(settings, argv[1:], out)
        if argv[0] == "backup":
            return _run_backup(settings, argv[1:], out)
        if argv[0] == "restore":
            return _run_restore(settings, argv[1:], out)

        if len(argv) < 2:
            raise JarvisError(f"Falta a ação. {USAGE}")
        module, action, *words = argv
        if not registry.has(module):
            raise JarvisError(f"Módulo desconhecido: {module}. Veja: jarvis help")
        info = registry.find_action(module, action)
        if info is None:
            raise JarvisError(f"Ação desconhecida: {module} {action}. Veja: jarvis help")
        cmd = Command(module=module, action=action, args=parse_action_args(info, words))

        with Database.open(settings.db_path) as db:
            registry.init_all(db)
            ctx = Context.create(db, settings.zone, source=Source.terminal)
            response = registry.dispatch(cmd, ctx)
    except JarvisError as exc:
        print(f"Erro: {exc.message}", file=err)
        return 1

    if response.ok:
        print(response.message, file=out)
        return 0
    print(f"Erro: {response.message}", file=err)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
