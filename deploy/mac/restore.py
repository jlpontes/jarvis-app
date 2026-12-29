"""Volta o Jarvis instalado para um backup.

make restaurar                                    mostra a lista dos backups deste Mac
make restaurar ARQUIVO=~/Downloads/x.jarvis       usa este arquivo (pede a senha da cópia)
"""

import re
import subprocess
import sys
from pathlib import Path

import launch_agents

JARVIS = Path.home() / ".jarvis-app" / "bin" / "jarvis"
ENV_FILE = Path.home() / ".jarvis-app" / "production.env"
SHOWN = 20
_NAME = re.compile(r"(jarvis|pre-restore)-(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})\d{2}\.db")


def _folder() -> Path:
    found = re.search(r"(?m)^JARVIS_BACKUP_DIR='?([^'\n]+)", ENV_FILE.read_text(encoding="utf-8"))
    return Path(found[1]) if found else Path.home() / "Jarvis-backups"


def _backups(folder: Path) -> list[tuple[Path, str]]:
    """Do mais novo para o mais antigo, com a data para ler."""
    found: list[tuple[str, Path, str]] = []
    for path in folder.glob("*.db"):
        if match := _NAME.fullmatch(path.name):
            kind, year, month, day, hour, minute = match.groups()
            label = f"{day}/{month}/{year} às {hour}:{minute}"
            if kind == "pre-restore":
                label += "  (como estava antes de uma restauração)"
            found.append(("".join(match.groups()[1:]), path, label))
    return [(path, label) for _, path, label in sorted(found, reverse=True)]


def _choose() -> tuple[Path, str]:
    backups = _backups(_folder())
    if not backups:
        sys.exit(f"Nenhum backup em {_folder()}.")
    for number, (_, label) in enumerate(backups[:SHOWN], start=1):
        print(f"{number:3}. {label}")
    choice = input("Voltar para qual? (número, ou Enter para desistir) ").strip()
    if not choice.isascii() or not choice.isdigit() or not 1 <= int(choice) <= len(backups[:SHOWN]):
        sys.exit("Nada mudou.")
    path, label = backups[int(choice) - 1]
    return path, label.split("  ")[0]


def main() -> None:
    if not ENV_FILE.is_file():
        sys.exit("O Jarvis ainda não está instalado. Rode: make install")
    if given := " ".join(sys.argv[1:]).strip():
        path = Path(given).expanduser()
        if not path.is_file():
            sys.exit(f"Arquivo não encontrado: {path}")
        label = path.name
    else:
        path, label = _choose()
    print(f"O Jarvis volta a ser como em {label}. O que foi anotado depois sai.")
    print("O estado de agora fica guardado, então dá para desfazer.")
    if input("Escreva sim para continuar: ").strip().lower() != "sim":
        sys.exit("Nada mudou.")

    launch_agents.stop_all()
    try:
        failed = subprocess.run([str(JARVIS), "restore", str(path)], check=False).returncode != 0
    finally:
        launch_agents.start_all()
    if failed:
        sys.exit("A restauração falhou. O Jarvis foi religado; veja a mensagem acima.")
    print('Pronto. Para desfazer, rode de novo e escolha o "como estava antes" mais novo.')


if __name__ == "__main__":
    main()
