"""Troca a senha do Jarvis instalado neste Mac. Uso: make senha"""

import getpass
import re
import secrets
import sys
from pathlib import Path

ENV_FILE = Path.home() / ".jarvis-app" / "production.env"
MIN_LENGTH = 16


def main() -> None:
    if not ENV_FILE.is_file():
        sys.exit("O Jarvis ainda não está instalado. Rode: make install")
    print(f"Pelo menos {MIN_LENGTH} caracteres. Uma frase curta funciona bem.")
    password = getpass.getpass("Senha nova: ")
    if len(password) < MIN_LENGTH:
        sys.exit("Curta demais. Nada mudou.")
    if "'" in password or "\\" in password:
        sys.exit("Não use aspas simples nem barra invertida. Nada mudou.")
    if getpass.getpass("Repita: ") != password:
        sys.exit("As senhas não são iguais. Nada mudou.")

    text = ENV_FILE.read_text(encoding="utf-8")
    # A chave nova desloga os aparelhos que entraram com a senha antiga.
    for name, value in (
        ("JARVIS_PASSWORD", password),
        ("JARVIS_SECRET_KEY", secrets.token_urlsafe(32)),
    ):
        line = f"{name}='{value}'"
        text = re.sub(rf"(?m)^{name}=.*$", lambda _, line=line: line, text)
    ENV_FILE.write_text(text, encoding="utf-8")
    print("Senha trocada. Entre de novo nos seus aparelhos.")


if __name__ == "__main__":
    main()
