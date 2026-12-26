"""Assina um calendário (só leitura) no Jarvis instalado neste Mac. Uso: make agenda"""

import getpass
import re
import sys
from pathlib import Path

ENV_FILE = Path.home() / ".jarvis-app" / "production.env"
NAME = "JARVIS_CALENDARS"


def main() -> None:
    if not ENV_FILE.is_file():
        sys.exit("O Jarvis ainda não está instalado. Rode: make install")
    text = ENV_FILE.read_text(encoding="utf-8")
    found = re.search(rf"(?m)^{NAME}='(.*)'$", text)
    feeds = dict(pair.split("=", 1) for pair in (found[1] if found else "").split())
    print("Calendários assinados:", ", ".join(feeds) or "nenhum")
    name = input("Nome curto, sem espaço (ex.: Pessoal): ").strip()
    if not re.fullmatch(r"\w{1,30}", name):
        sys.exit("Use só letras e números. Nada mudou.")
    print("Cole o endereço secreto em formato iCal. Ele não aparece na tela.")
    url = getpass.getpass("Endereço (vazio tira este calendário): ").strip()
    if not url:
        feeds.pop(name, None)
    elif re.fullmatch(r"(https|webcal)://[^\s'\\]+", url):
        feeds[name] = url
    else:
        sys.exit("O endereço precisa começar com https:// ou webcal://. Nada mudou.")

    line = f"{NAME}='{' '.join(f'{k}={v}' for k, v in feeds.items())}'"
    if found:
        text = re.sub(rf"(?m)^{NAME}=.*$", lambda _: line, text)
    else:
        text = f"{text.rstrip()}\n{line}\n"
    ENV_FILE.write_text(text, encoding="utf-8")
    print("Pronto. A agenda aparece em instantes.")


if __name__ == "__main__":
    main()
