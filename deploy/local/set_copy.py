"""Liga ou desliga a cópia cifrada diária. Mac: make copia. Windows: jarvis.cmd copia"""

import getpass
import re
import sys
import time
from pathlib import Path

import services
from services import ENV_FILE

MIN_LENGTH = 12
WAIT_SECONDS = 30


def _set(text: str, values: dict[str, str]) -> str:
    """Troca as linhas da cópia; sem valores, só tira."""
    text = re.sub(r"(?m)^JARVIS_COPY_(DIR|PASSWORD)=.*\n?", "", text)
    return text.rstrip() + "\n" + "".join(f"{name}='{value}'\n" for name, value in values.items())


def _copies(folder: Path) -> set[str]:
    return {path.name for path in folder.glob("jarvis-*.jarvis")}


def main() -> None:
    services.require_installed()
    before = ENV_FILE.read_text(encoding="utf-8")
    print("A cópia vai cifrada: sem a senha, ninguém abre. Escolha uma pasta fora daqui,")
    print("como um disco externo ou uma pasta que a sua nuvem pessoal sincroniza.")
    answer = input("Pasta (vazio desliga a cópia): ").strip().strip("'\"")
    if not answer:
        ENV_FILE.write_text(_set(before, {}), encoding="utf-8")
        print("Cópia diária desligada. As que já existem continuam lá.")
        return
    if not services.WINDOWS:  # uma pasta arrastada para o terminal do Mac vem com "\\ "
        answer = answer.replace("\\ ", " ")
    folder = Path(answer).expanduser().absolute()
    if not folder.is_dir():
        sys.exit(f"Esta pasta não existe: {folder}. Nada mudou.")

    print(f"Pelo menos {MIN_LENGTH} caracteres. Guarde num gerenciador de senhas: sem ela, a cópia")
    print("não serve para nada.")
    password = getpass.getpass("Senha da cópia: ")
    if len(password) < MIN_LENGTH:
        sys.exit("Curta demais. Nada mudou.")
    if any(bad in f"{password}{folder.as_posix()}" for bad in ("'", "\\", "\n")):
        sys.exit("Não use aspas simples nem barra invertida na senha ou na pasta. Nada mudou.")
    if getpass.getpass("Repita: ") != password:
        sys.exit("As senhas não são iguais. Nada mudou.")

    already = _copies(folder)
    values = {"JARVIS_COPY_DIR": folder.as_posix(), "JARVIS_COPY_PASSWORD": password}
    ENV_FILE.write_text(_set(before, values), encoding="utf-8")
    # O sistema pode deixar este terminal escrever na pasta e proibir o serviço que roda sozinho.
    # Por isso quem grava a primeira cópia é o próprio serviço.
    services.run_backup()
    for _ in range(WAIT_SECONDS):
        if new := _copies(folder) - already:
            print(f"Pronto: {max(new)}. A partir de agora, uma cópia por dia.")
            return
        time.sleep(1)
    if already:
        print("Configuração guardada. Se já havia uma cópia de hoje, a próxima sai amanhã.")
        return
    ENV_FILE.write_text(before, encoding="utf-8")
    sys.exit(
        "O serviço de backup não conseguiu gravar nesta pasta, então nada mudou. O sistema\n"
        "pode proibir Documentos, Mesa, discos externos e pastas de rede. Tente outra pasta, ou\n"
        "baixe a cópia pelo app."
    )


if __name__ == "__main__":
    main()
