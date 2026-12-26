"""O diário é pessoal. Isto procura o que costuma ser dado da empresa ou segredo.

Não prova que um texto é seguro: pega os descuidos comuns, como colar um pedaço de log.
"""

import re

_CHECKS: list[tuple[str, re.Pattern[str]]] = [
    ("uma senha ou chave", re.compile(
        r"\b(?:senha|password|passwd|pwd|token|secret|api[_-]?key)\b\s*(?:[:=]|é)\s*\S+", re.I)),
    ("um endereço de rede", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("um e-mail", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("um endereço interno", re.compile(
        r"\b[\w-]+(?:\.[\w-]+)*\.(?:local|corp|intra|intranet|internal|lan)\b", re.I)),
    ("um CPF ou CNPJ", re.compile(
        r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")),
    # PROD.FOLHA.ENTRADA: três ou mais partes em maiúsculas, de até 8 letras.
    ("o nome de um arquivo do mainframe", re.compile(
        r"(?<![\w.])[A-Z#$@][A-Z0-9#$@]{0,7}(?:\.[A-Z#$@][A-Z0-9#$@]{0,7}){2,}(?![\w.])")),
    ("uma chave comprida", re.compile(r"\b(?=\w*\d)(?=\w*[A-Za-z])[A-Za-z0-9_-]{32,}\b")),
]  # fmt: skip


def looks_private(text: str) -> str | None:
    """ "um e-mail (ana@…)", ou None. Mostra só o começo do que achou."""
    for what, pattern in _CHECKS:
        if match := pattern.search(text):
            return f"{what} ({match[0][:6]}…)"
    return None
