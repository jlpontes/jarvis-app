"""Regras que conferem a IA. Elas não adivinham: na dúvida, pedem o ok da pessoa."""

import re
import unicodedata
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from jarvis.modules.finance.models import AddTransactionArgs
from jarvis.modules.finance.money import parse_amount

_NUMBER = re.compile(r"(\d[\d.,]*)\s*(mil\b|k\b)?", re.IGNORECASE)


def amounts_in(text: str) -> set[Decimal]:
    """Os valores escritos num texto: "gastei 32,50" → {32.50}; "3 mil" → {3000}."""
    found: set[Decimal] = set()
    for number, thousand in _NUMBER.findall(text):
        try:
            amount = parse_amount(number.rstrip(".,"))
        except ValueError:
            continue
        found.add(amount * 1000 if thousand else amount)
    return found


def doubt_about(args: BaseModel, user_texts: Iterable[str]) -> str | None:
    """Motivo para NÃO executar sozinho, ou None se dá para confiar.

    Um modelo local às vezes inventa ou troca um valor. Se o número não está no que a pessoa
    escreveu, o lançamento vira proposta.
    """
    if isinstance(args, AddTransactionArgs):
        said = {amount for text in user_texts for amount in amounts_in(text)}
        if args.amount not in said:
            return "o valor não aparece na mensagem"
    return None


def mistake_in(args: BaseModel, today: date) -> str | None:
    """Erro certo, que a IA deve corrigir antes de executar. "Quinta gastei 60" é a que passou."""
    if isinstance(args, AddTransactionArgs) and args.date and args.date > today:
        return (
            f"{args.date.isoformat()} ainda não chegou. Se o dinheiro já foi gasto ou recebido, "
            "chame de novo com a data passada; se ainda vai acontecer, crie uma tarefa"
        )
    return None


_SAYS_DONE = re.compile(
    r"\b(anotei|registrei|adicionei|criei|lancei|marquei|conclu[ií]|editei|mudei|alterei|atualizei"
    r"|apaguei|removi|exclu[ií]|abri|agendei)\b"
    # "Registrado." no começo da frase é promessa; "a tarefa concluída ontem" é só consulta.
    r"|(?:^|[.!?]\s+)(feito|anotad[oa]|registrad[oa]|adicionad[oa]|criad[oa]|lançad[oa]"
    r"|marcad[oa]|conclu[ií]d[oa]|editad[oa]|alterad[oa]|apagad[oa]|removid[oa]|agendad[oa])\b",
    re.IGNORECASE,
)
_SAYS_WAITING = re.compile(
    r"\b(aguard\w+|esper\w+|preciso d\w+)\b[^.!?]*\b(ok|aprova\w+|confirma\w+)\b", re.IGNORECASE
)


def false_claim(reply: str, *, changed: bool, proposed: bool) -> str | None:
    """O que a resposta diz ter feito sem ter feito, ou None. Pergunta não é afirmação."""
    if proposed:
        return None
    if _SAYS_WAITING.search(reply):
        return "que espera o ok"
    if not changed and _SAYS_DONE.search(reply):
        return "que fez a mudança"
    return None


_YES = {"sim", "ok", "pode", "pode sim", "sim pode", "confirmo", "confirma", "isso", "manda ver"}
_NO = {"nao", "nao pode", "cancela", "deixa", "deixa pra la", "nao precisa"}


def plain_answer(text: str) -> bool | None:
    """True para um "sim" puro, False para um "não" puro, None para qualquer outra coisa.

    Quem decide é uma lista fixa, nunca a IA: "sim, mas muda a data" não é um sim.
    """
    plain = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in plain if unicodedata.category(c) != "Mn")
    plain = " ".join(re.sub(r"[^\w\s]", " ", plain).split())
    if plain in _YES:
        return True
    if plain in _NO:
        return False
    return None
