"""Regras que conferem a IA. Elas não adivinham: na dúvida, pedem o ok da pessoa."""

import re
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from jarvis.core.clock import NUMBER_WORDS, clocks_in
from jarvis.core.text import plain
from jarvis.modules.agenda.models import CreateArgs
from jarvis.modules.finance.models import AddTransactionArgs
from jarvis.modules.finance.money import parse_amount
from jarvis.modules.investments.models import (
    InvestmentMoveArgs,
    InvestmentUpdateArgs,
    NewInvestmentArgs,
)
from jarvis.modules.planning.models import NewBillArgs, PayBillArgs
from jarvis.modules.routine.models import CheckinArgs
from jarvis.modules.tasks.models import AddTaskArgs

_NUMBER = re.compile(r"(\d[\d.,]*)\s*(mil\b|k\b)?", re.IGNORECASE)


# "300 em 3 vezes" também diz 100. Em "5x de 40" o valor da parcela já está dito.
_TIMES = re.compile(r"\bem (\d{1,2}) ?(?:x|vezes|parcelas)\b(?! de)")


def amounts_in(text: str) -> set[Decimal]:
    """Os valores escritos num texto: "gastei 32,50" → {32.50}; "3 mil" → {3000}."""
    found: set[Decimal] = set()
    for number, thousand in _NUMBER.findall(text):
        try:
            amount = parse_amount(number.rstrip(".,"))
        except ValueError:
            continue
        found.add(amount * 1000 if thousand else amount)
    if (times := _TIMES.search(plain(text))) and (count := int(times[1])) > 1:
        found |= {(amount / count).quantize(Decimal("0.01")) for amount in found}
    return found


_HOURS = {"uma": 1, "duas": 2, "tres": 3, "quatro": 4}
_HOUR = re.compile(
    r"\b(?P<n>\d{1,2}(?:[.,]5)?|" + "|".join(_HOURS) + r")\s*(?:h|horas?)\b\s*(?P<half>e meia)?"
    r"|\b(?P<h>\d{1,2})h(?P<m>\d{2})\b"
)


def quantities_in(text: str) -> set[int]:
    """Quantidades de um hábito, com as horas em minutos: "estudei 1h30" → contém 90."""
    said = plain(text)
    found = {int(n) for n in re.findall(r"\d+", said)}
    found |= {n for word, n in NUMBER_WORDS.items() if re.search(rf"\b{word}\b", said)}
    if "meia hora" in said:
        found.add(30)
    if "hora e meia" in said:
        found.add(90)
    for match in _HOUR.finditer(said):
        if match["h"]:
            found.add(int(match["h"]) * 60 + int(match["m"]))
            continue
        hours = _HOURS.get(match["n"]) or float(match["n"].replace(",", "."))
        found.add(round(hours * 60) + (30 if match["half"] else 0))
    return found


def _moment_of(args: BaseModel) -> tuple[date | None, list[str]]:
    """O dia e as horas que a IA preencheu, numa tarefa ou num compromisso."""
    if isinstance(args, AddTaskArgs):
        return args.due_date, [args.due_time] if args.due_time else []
    if isinstance(args, CreateArgs):
        return args.date, [t for t in (args.start_time, args.end_time) if t]
    return None, []


def _values_of(args: BaseModel) -> list[Decimal]:
    """Os números que a pessoa precisa ter dito para a IA gravar sozinha."""
    match args:
        case AddTransactionArgs() | NewBillArgs() | PayBillArgs() | InvestmentMoveArgs():
            values = [args.amount]
        case InvestmentUpdateArgs():
            values = [args.balance, args.earned]
        case NewInvestmentArgs():
            values = [args.balance, args.invested, args.rate]
        case _:
            values = []
    return [value for value in values if value]


def _clocks_said(user_texts: Iterable[str], now: datetime) -> set[str]:
    return {o for text in user_texts for c in clocks_in(text, now) for o in c.options}


def doubt_about(args: BaseModel, user_texts: Iterable[str], now: datetime) -> str | None:
    """Motivo para NÃO executar sozinho, ou None se dá para confiar.

    Um modelo local às vezes inventa ou troca um valor ou uma hora. Se não está no que a pessoa
    escreveu, vira proposta.
    """
    user_texts = list(user_texts)
    if not set(_values_of(args)) <= {n for text in user_texts for n in amounts_in(text)}:
        return "o valor não aparece na mensagem"
    _, clocks = _moment_of(args)
    if clocks and not set(clocks) <= _clocks_said(user_texts, now):
        return "a hora não aparece na mensagem"
    if (
        isinstance(args, CheckinArgs)
        and args.amount is not None
        and args.amount not in {n for text in user_texts for n in quantities_in(text)}
    ):
        return "a quantidade não aparece na mensagem"
    return None


# "gastei 35" como descrição não diz com o quê.
_NO_SUBJECT = {
    "algo",
    "coisa",
    "compra",
    "definido",
    "desconhecido",
    "descricao",
    "despesa",
    "dinheiro",
    "diverso",
    "diversos",
    "especificada",
    "especificado",
    "gastei",
    "gasto",
    "identificada",
    "identificado",
    "informada",
    "informado",
    "nao",
    "pagamento",
    "paguei",
    "reais",
    "real",
    "recebi",
    "receita",
    "sem",
    "valor",
}


def _says_nothing(description: str) -> bool:
    words = set(re.findall(r"[a-z]{3,}", plain(description)))
    return not words - _NO_SUBJECT


def without_invented_time[T: BaseModel](args: T, user_texts: Iterable[str], now: datetime) -> T:
    """Ninguém disse hora nenhuma: a que a IA pôs ("de manhã" → 09:00) sai, sem discussão."""
    _, clocks = _moment_of(args)
    if not clocks or _clocks_said(user_texts, now):
        return args
    fields = ("start_time", "end_time") if isinstance(args, CreateArgs) else ("due_time",)
    return args.model_copy(update=dict.fromkeys(fields))


_REMIND = re.compile(r"\bme (lembr|avis)\w+")


def forgotten_time(args: BaseModel, said: str, now: datetime) -> str | None:
    """A única hora de um "me lembra às 20h", se a tarefa veio sem ela. Sem hora não há aviso."""
    if not isinstance(args, AddTaskArgs) or args.due_time or not _REMIND.search(plain(said)):
        return None
    clocks = list(clocks_in(said, now))
    return clocks[0].options[0] if len(clocks) == 1 and clocks[0].options else None


def mistake_in(args: BaseModel, now: datetime) -> str | None:
    """Erro certo, que a IA deve corrigir antes de executar. "Quinta gastei 60" é a que passou."""
    if isinstance(args, AddTransactionArgs) and args.date and args.date > now.date():
        return (
            f"{args.date.isoformat()} ainda não chegou. Se o dinheiro já foi gasto ou recebido, "
            "chame de novo com a data passada; se ainda vai acontecer, crie uma tarefa"
        )
    if isinstance(args, AddTransactionArgs) and _says_nothing(args.description):
        return "não dá para saber do que é esse dinheiro. Pergunte à pessoa, sem registrar nada"
    if isinstance(args, CreateArgs) and args.yearly:
        return None  # um aniversário pode vir com o ano em que a pessoa nasceu
    day, clocks = _moment_of(args)
    if day and clocks and f"{day.isoformat()} {clocks[0]}" < f"{now:%Y-%m-%d %H:%M}":
        return f"{clocks[0]} de {day:%d/%m} já passou. Pergunte à pessoa para quando é"
    if isinstance(args, CreateArgs) and args.date < now.date():
        return f"{args.date:%d/%m} já passou. Confira o dia com a pessoa"
    return None


_SAYS_DONE = re.compile(
    r"\b(anotei|registrei|adicionei|criei|lancei|marquei|conclu[ií]|editei|mudei|alterei|atualizei"
    r"|apaguei|removi|exclu[ií]|abri|agendei)\b"
    # "Registrado." no começo da frase é promessa; "a tarefa concluída ontem" é só consulta.
    r"|(?:^|[.!?]\s+|\b(?:beleza|certo|ok|pronto|boa|perfeito)[,!]?\s+)(feito|anotad[oa]|registrad[oa]|adicionad[oa]|criad[oa]|lançad[oa]"
    r"|marcad[oa]|conclu[ií]d[oa]|editad[oa]|alterad[oa]|apagad[oa]|removid[oa]|agendad[oa])\b",
    re.IGNORECASE,
)
# "Vou criar o lembrete agora." e nada mais. Com pergunta na frase, é conversa.
_PROMISES = re.compile(
    r"\bvou (criar|anotar|registrar|marcar|adicionar|lançar|mudar)\b[^?]*$", re.IGNORECASE
)
# "Já está na lista de concluídas." Só vale para quem consultou ou mudou algo nesta resposta.
_SAYS_ALREADY = re.compile(
    r"\bj[áa]\s+(est[áa]|foi|ficou|consta|aparece)\b[^.!?]*\b(conclu[ií]d|registrad)[oa]s?\b[^?]*$",
    re.IGNORECASE,
)
_SAYS_WAITING = re.compile(
    r"\b(aguard\w+|esper\w+|preciso d\w+)\b[^.!?]*\b(ok|aprova\w+|confirma\w+)\b", re.IGNORECASE
)


def false_claim(reply: str, *, changed: bool, proposed: bool, looked: bool = False) -> str | None:
    """O que a resposta diz ter feito sem ter feito, ou None. Pergunta não é afirmação.

    `looked`: alguma ferramenta rodou, então "já está concluída" pode ter vindo dela.
    """
    if proposed:
        return None
    if _SAYS_WAITING.search(reply):
        return "que espera o ok"
    if not changed and (_SAYS_DONE.search(reply) or _PROMISES.search(reply)):
        return "que fez a mudança"
    if not changed and not looked and _SAYS_ALREADY.search(reply):
        return "que já estava feito"
    return None


# Mensagens em que a pessoa fala da tarefa sem dizer o nome dela.
_POINTS = re.compile(
    r"\d|\b(fiz|feit[oa]s?|pront[oa]|termin\w+|conclu\w+|acab\w+|primeir\w+|segund[oa]|terceir\w+"
    r"|ultim\w+|ess[ea]s?|est[ea]s?|isso|tod[oa]s|tudo|[nd]?el[ea]s?|duas|tres)\b"
)
_EMPTY = {
    "para",
    "pelo",
    "pela",
    "como",
    "mais",
    "hoje",
    "amanha",
    "ontem",
    "que",
    "com",
    "por",
    "uma",
    "uns",
    "das",
    "dos",
    "nas",
    "nos",
    "meu",
    "seu",
    "sua",
    "tarefa",
    "tarefas",
    "apaga",
    "apague",
    "apagar",
    "tira",
    "remove",
    "remova",
    "exclui",
}


def _stems(text: str) -> set[str]:
    """O começo das palavras que dizem algo: "Ligar" e "liguei" viram "lig"."""
    return {w[:3] for w in re.findall(r"\w{3,}", plain(text)) if w not in _EMPTY}


def unrelated(target: str, user_texts: Iterable[str]) -> bool:
    """A pessoa não falou desse item? "Já almocei" não conclui "Ligar para o dentista"."""
    said = " ".join(user_texts)
    return not _POINTS.search(plain(said)) and not (_stems(said) & _stems(target))


_YES = {"sim", "ok", "pode", "pode sim", "sim pode", "confirmo", "confirma", "isso", "manda ver"}
_NO = {"nao", "nao pode", "cancela", "deixa", "deixa pra la", "nao precisa"}


_UNDO = re.compile(r"(pode )?(desfaz|desfazer|desfaca)( isso| tudo| o que voce fez)?( por favor)?")


def asks_undo(text: str) -> bool:
    """Um "desfaz" puro. "Desfaz a consulta de terça" é outro pedido, e vai para a IA."""
    return bool(_UNDO.fullmatch(" ".join(re.sub(r"[^\w\s]", " ", plain(text)).split())))


def plain_answer(text: str) -> bool | None:
    """True para um "sim" puro, False para um "não" puro, None para qualquer outra coisa.

    Quem decide é uma lista fixa, nunca a IA: "sim, mas muda a data" não é um sim.
    """
    words = " ".join(re.sub(r"[^\w\s]", " ", plain(text)).split())
    if words in _YES:
        return True
    if words in _NO:
        return False
    return None
