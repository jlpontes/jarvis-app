"""Regras que conferem a IA. Elas não adivinham: na dúvida, pedem o ok da pessoa."""

import re
import unicodedata
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from jarvis.assistant.clock import clocks_in
from jarvis.modules.finance.models import AddTransactionArgs
from jarvis.modules.finance.money import parse_amount
from jarvis.modules.tasks.models import AddTaskArgs

_NUMBER = re.compile(r"(\d[\d.,]*)\s*(mil\b|k\b)?", re.IGNORECASE)


def _plain(text: str) -> str:
    """Minúsculas e sem acento."""
    split = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in split if unicodedata.category(c) != "Mn")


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


def doubt_about(args: BaseModel, user_texts: Iterable[str], now: datetime) -> str | None:
    """Motivo para NÃO executar sozinho, ou None se dá para confiar.

    Um modelo local às vezes inventa ou troca um valor ou uma hora. Se não está no que a pessoa
    escreveu, vira proposta.
    """
    if isinstance(args, AddTransactionArgs):
        said = {amount for text in user_texts for amount in amounts_in(text)}
        if args.amount not in said:
            return "o valor não aparece na mensagem"
    if isinstance(args, AddTaskArgs) and args.due_time:
        heard = {o for text in user_texts for c in clocks_in(text, now) for o in c.options}
        if args.due_time not in heard:
            return "a hora não aparece na mensagem"
    return None


def mistake_in(args: BaseModel, now: datetime) -> str | None:
    """Erro certo, que a IA deve corrigir antes de executar. "Quinta gastei 60" é a que passou."""
    if isinstance(args, AddTransactionArgs) and args.date and args.date > now.date():
        return (
            f"{args.date.isoformat()} ainda não chegou. Se o dinheiro já foi gasto ou recebido, "
            "chame de novo com a data passada; se ainda vai acontecer, crie uma tarefa"
        )
    if (
        isinstance(args, AddTaskArgs)
        and args.due_date
        and args.due_time
        and f"{args.due_date.isoformat()} {args.due_time}" < f"{now:%Y-%m-%d %H:%M}"
    ):
        return (
            f"{args.due_time} de {args.due_date:%d/%m} já passou. "
            "Pergunte à pessoa para quando é o lembrete"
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


# Mensagens em que a pessoa fala da tarefa sem dizer o nome dela.
_POINTS = re.compile(
    r"\d|\b(fiz|feit[oa]s?|pront[oa]|termin\w+|conclu\w+|acab\w+|primeir\w+|segund[oa]|terceir\w+"
    r"|ultim\w+|ess[ea]s?|est[ea]s?|isso|tod[oa]s|tudo|el[ea]s?|duas|tres)\b"
)
_EMPTY = {"para", "pelo", "pela", "como", "mais", "hoje", "amanha", "ontem"}


def _stems(text: str) -> set[str]:
    """O começo das palavras que dizem algo: "Ligar" e "liguei" viram "lig"."""
    return {w[:3] for w in re.findall(r"\w{4,}", _plain(text)) if w not in _EMPTY}


def unrelated(target: str, user_texts: Iterable[str]) -> bool:
    """A pessoa não falou desse item? "Já almocei" não conclui "Ligar para o dentista"."""
    said = " ".join(user_texts)
    return not _POINTS.search(_plain(said)) and not (_stems(said) & _stems(target))


_YES = {"sim", "ok", "pode", "pode sim", "sim pode", "confirmo", "confirma", "isso", "manda ver"}
_NO = {"nao", "nao pode", "cancela", "deixa", "deixa pra la", "nao precisa"}


def plain_answer(text: str) -> bool | None:
    """True para um "sim" puro, False para um "não" puro, None para qualquer outra coisa.

    Quem decide é uma lista fixa, nunca a IA: "sim, mas muda a data" não é um sim.
    """
    plain = " ".join(re.sub(r"[^\w\s]", " ", _plain(text)).split())
    if plain in _YES:
        return True
    if plain in _NO:
        return False
    return None
