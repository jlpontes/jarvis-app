"""Regras que conferem a IA. Elas não adivinham: na dúvida, pedem o ok da pessoa."""

import re
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel

from jarvis.assistant.told import Told, mentions, told
from jarvis.core.clock import NUMBER_WORDS, clocks_in, spans_in
from jarvis.core.dates import MONTHS, days_in, weekdays_in, weeks_in
from jarvis.core.spoken import cents_said, numbers_said, totals_said
from jarvis.core.text import plain
from jarvis.modules.agenda.models import AbsenceArgs, CreateArgs
from jarvis.modules.finance.models import DEFAULT_CATEGORY, AddTransactionArgs
from jarvis.modules.finance.money import parse_amount
from jarvis.modules.finance.places import guess_category
from jarvis.modules.goals.models import NewGoalArgs, NoteGoalArgs
from jarvis.modules.investments.models import (
    CorrectMoveArgs,
    InvestmentMoveArgs,
    InvestmentUpdateArgs,
    NewInvestmentArgs,
)
from jarvis.modules.planning.models import NewBillArgs, PayBillArgs
from jarvis.modules.routine.models import CheckinArgs, ChooseModeArgs, NewHabitArgs, RemindArgs
from jarvis.modules.tasks.models import AddTaskArgs, TaskIdArgs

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
    found |= {*numbers_said(text), *totals_said(text)}
    if cents := cents_said(text):
        found.add(cents[1])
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
    found |= {int(n) for n in numbers_said(text) if n == n.to_integral_value()}
    found |= {span.minutes for span in spans_in(text)}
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
        case CorrectMoveArgs():
            values = [args.amount]
        case AddTransactionArgs() | NewBillArgs() | PayBillArgs() | InvestmentMoveArgs():
            values = [args.amount]
        case InvestmentUpdateArgs():
            values = [args.balance, args.earned]
        case NewInvestmentArgs():
            values = [args.balance, args.invested, args.rate]
        case NewGoalArgs():
            values = [args.target, args.current]
        case NoteGoalArgs():
            values = [args.added, args.total]
        case _:
            values = []
    return [value for value in values if value]


_COUNT = rf"(?:\d{{1,3}}|{'|'.join(NUMBER_WORDS)})"
# "Às 10h antes da aula" é um horário, e não dez horas antes.
_BEFORE = re.compile(
    r"\b(?<!\bàs )(?<!\bas )(?<!\bdas )(?:(?P<half>meia hora)"
    rf"|(?P<h>{_COUNT}) ?(?:horas?|hrs?|h)(?: e (?P<more>meia)| ?(?:e )?"
    rf"(?P<m>{_COUNT}(?: e {_COUNT})?)(?: ?min(?:utos?)?)?)?"
    rf"|(?P<min>{_COUNT}(?: e {_COUNT})?) ?min(?:utos?)?"
    rf"|(?P<days>{_COUNT} (?:dias?|semanas?))) (?:antes|de anteced[êe]ncia)\b",
    re.IGNORECASE,
)


def _count(text: str) -> int:
    """ "quarenta e cinco" → 45."""
    return sum(int(w) if w.isdigit() else NUMBER_WORDS[w] for w in text.lower().split(" e "))


def _earlier(text: str) -> tuple[timedelta | None, str]:
    """ "às 10h, me lembra 1 hora antes" → uma hora, e a frase sem esse pedaço: o "2h" de "2h
    antes" não é um horário."""
    if not (match := _BEFORE.search(text)):
        return None, text
    rest = f"{text[: match.start()]} {text[match.end() :]}"
    if match["days"]:
        return timedelta(days=1), rest
    if match["half"]:
        return timedelta(minutes=30), rest
    if match["min"]:
        return timedelta(minutes=_count(match["min"])), rest
    minutes = 30 if match["more"] else _count(match["m"]) if match["m"] else 0
    return timedelta(hours=_count(match["h"]), minutes=minutes), rest


def _back(clock: str, lead: timedelta) -> str | None:
    """None se a conta cai no dia anterior: aí a hora sozinha não diz tudo."""
    at = datetime.strptime(clock, "%H:%M")
    return f"{at - lead:%H:%M}" if (at - lead).date() == at.date() else None


def _clocks_said(user_texts: Iterable[str], now: datetime) -> set[str]:
    """As horas da conversa e, com um "1 hora antes", também as que saem dessa conta."""
    found = [_earlier(text) for text in user_texts]
    said = {o for _, text in found for c in clocks_in(text, now) for o in c.options}
    said |= {o for _, text in found for span in spans_in(text) for o in span.options}
    leads = [lead for lead, _ in found if lead]
    return said | {back for clock in said for lead in leads if (back := _back(clock, lead))}


NOT_THIS_HABIT = "a pessoa não citou esse hábito"
_PAYS = re.compile(
    r"\b(?:pag\w+|quit\w+|pix|debit\w+|transfer\w+|boleto|caiu|caido|receb\w+|deposit\w+|baixa"
    r"|marc\w+|acert\w+|feit[oa]|fiz|foi|entrou)\b"
)


def _this_habit(args: CheckinArgs, user_texts: list[str]) -> bool:
    """Citado agora, ou antes e completado agora: "estudei 25", "mais 30". Senão, a IA pode estar
    repetindo o registro da mensagem anterior."""
    if mentions(user_texts[0], args.habit):
        return True
    completes = args.amount is not None and args.amount in quantities_in(user_texts[0])
    return completes and any(mentions(text, args.habit) for text in user_texts[1:])


def _day_not_cited(args: BaseModel, said: str, today: date) -> bool:
    """A pessoa citou um dia, e a IA usou outro. Sem dia na frase, não há o que comparar."""
    if isinstance(args, AddTaskArgs):
        day = args.due_date
    elif isinstance(args, CreateArgs | ChooseModeArgs | AddTransactionArgs | CheckinArgs):
        day = args.date
    else:
        return False
    if isinstance(args, CreateArgs) and args.yearly:  # "7 de julho de 1964" é o dia em que nasceu
        return False
    cited = {d for found in days_in(said, today) for d in (found.after, found.before) if d}
    if not day or not cited or re.search(r"\b(?:antes|vespera)\b", plain(said)):
        return False
    if any(start <= day <= end for start, end in weeks_in(said, today).values()):
        return False
    last = args.until if isinstance(args, ChooseModeArgs) and args.until else day
    if any(day <= other <= last for other in cited):
        return False
    return day == today or day.weekday() not in weekdays_in(said)


def doubt_about(args: BaseModel, user_texts: Iterable[str], now: datetime) -> str | None:
    """Motivo para NÃO executar sozinho, ou None se dá para confiar.

    Um modelo local às vezes inventa ou troca um valor ou uma hora. Se não está no que a pessoa
    escreveu, vira proposta.
    """
    user_texts = list(user_texts)
    said = {n for text in user_texts for n in amounts_in(text)}
    if isinstance(args, NoteGoalArgs):  # "terminei um livro", "li dois capítulos"
        said |= {Decimal(n) for text in user_texts for n in quantities_in(text)}
    if not set(_values_of(args)) <= said:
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
    if user_texts and _day_not_cited(args, user_texts[0], now.date()):
        return "o dia não é o que a pessoa citou"
    if user_texts and _told(args, user_texts[0]) is Told.unclear:
        return "não ficou claro se isso já aconteceu"
    if isinstance(args, CheckinArgs) and user_texts and not _this_habit(args, user_texts):
        return NOT_THIS_HABIT
    if isinstance(args, PayBillArgs) and user_texts:
        cited = any(mentions(text, args.bill) for text in user_texts)
        # "A internet caiu" não é um pagamento; "o salário caiu" é.
        fell = r"\bcai\w+" if _BILL_OF.search(plain(args.bill)) else r"$^"
        paid = any(_PAYS.search(re.sub(fell, "", plain(text))) for text in user_texts)
        if not cited or not paid:
            return "a pessoa não disse que pagou essa conta"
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


def without_invented_goal[T: BaseModel](args: T, user_texts: Iterable[str]) -> T:
    """ "Corri 5 km" não diz quantas vezes por semana: o hábito nasce sem essa meta."""
    if not isinstance(args, NewHabitArgs) or args.per_week is None:
        return args
    texts = list(user_texts)
    daily = re.compile(r"\b(?:tod[oa]s? (?:os |as )?(?:dias?|manhas?|noites?)|por dia|diari\w+)\b")
    if any(args.per_week in quantities_in(t) or daily.search(plain(t)) for t in texts):
        return args
    fields = args.model_dump(exclude_unset=True, exclude={"per_week"})
    return type(args).model_validate(fields)


def without_invented_time[T: BaseModel](args: T, user_texts: Iterable[str], now: datetime) -> T:
    """Ninguém disse hora nenhuma: a que a IA pôs ("de manhã" → 09:00) sai, sem discussão."""
    _, clocks = _moment_of(args)
    if not clocks or _clocks_said(user_texts, now):
        return args
    fields = ("start_time", "end_time") if isinstance(args, CreateArgs) else ("due_time",)
    return args.model_copy(update=dict.fromkeys(fields))


_REMIND = re.compile(r"\bme (lembr|avis)\w+")


def _told(args: BaseModel, said: str) -> Told | None:
    """Se a pessoa contou que fez, para as ações que registram algo como feito."""
    if not said or not isinstance(args, CheckinArgs | PayBillArgs):
        return None
    if isinstance(args, PayBillArgs):
        return told(said, args.bill, money=True)
    return told(said, args.habit)


def forgotten_time(args: BaseModel, said: str, now: datetime) -> str | None:
    """A única hora de um "me lembra às 20h", se a tarefa veio sem ela. Sem hora não há aviso."""
    if not isinstance(args, AddTaskArgs) or args.due_time or not _REMIND.search(plain(said)):
        return None
    away = args.due_date is not None and args.due_date != now.date()
    lead, rest = _earlier(said)
    clocks = list(clocks_in(rest, now, dated=away))
    if len(clocks) != 1 or not clocks[0].options:
        return None
    return _back(clocks[0].options[0], lead) if lead else clocks[0].options[0]


_UNTIL = re.compile(r"\bate (?:[ao] )?(?:dia )?$")
_NOW = re.compile(r"\b(hoje|agora)\b")
_UNTIL_WEEK = re.compile(r"\bate (?:[ao] )?(?:semana|mes|proxim|outra)")


def _another_day(said: str, today: date) -> bool:
    """O modo é para outro dia? "Até sexta tô de férias" começa hoje."""
    text = plain(said)
    if _NOW.search(text):
        return False
    if weeks_in(said, today) and not _UNTIL_WEEK.search(text):
        return True
    return any(
        day.after and day.after > today and not _UNTIL.search(plain(said[: day.span[0]]))
        for day in days_in(said, today)
    )


# "Dia primeiro", "quinto dia útil", "no fim do mês": os dias que cada um pode querer dizer.
_DAY_WORDS = [
    (re.compile(r"\bprimeiro\b"), range(1, 2)),
    (re.compile(r"\butil\b"), range(1, 10)),
    (re.compile(r"\bquinto\b"), range(5, 10)),
    (re.compile(r"\bultimo\b|\b(fim|final) do mes\b"), range(28, 32)),
    (re.compile(r"\b(comeco|inicio) do mes\b"), range(1, 6)),
]


def _says_day(day: int, texts: Iterable[str], today: date) -> bool:
    return any(
        day in map(int, re.findall(r"\d+", text))
        or Decimal(day) in numbers_said(text)
        or any(day in days and words.search(plain(text)) for words, days in _DAY_WORDS)
        or any(
            d and d.day == day
            for found in days_in(text, today)
            for d in (found.after, found.before)
        )
        for text in texts
    )


def _other_absence(args: AbsenceArgs, said: str, today: date) -> str | None:
    """ "Faltei hoje" não pode virar falta na aula de segunda. Dia que ainda vem não é o da falta:
    "faltei, mas amanhã eu vou"."""
    cited = {
        day
        for found in days_in(said, today)
        for day in (found.after, found.before)
        if day and day <= today
    }
    if not args.missed or not cited or args.date in cited:
        return None
    return (
        "a pessoa falou de um dia, e a falta seria em outro. Chame com"
        f" date={max(cited).isoformat()!r};"
        " se nesse dia não há aula na agenda, diga isso e pergunte qual foi"
    )


_NOTICE = r"(?:aviso|lembrete|notifica)"
# "Não me deixa esquecer de ler" pede o aviso, e não o fim dele.
_STOP = re.compile(
    rf"\bpara (?:de|com|(?:[ao]s? )?{_NOTICE})|\b(?:parar|pare|chega)\b"
    rf"|\btir[ae]r? (?:\w+ )?{_NOTICE}"
    r"|\b(?:deslig|desativ|cancel|remov|apag|exclu|silenci)\w+"
    rf"|\bsem (?:\w+ )?{_NOTICE}"
    r"|\bnao (?:\w+ ){0,3}?(?:lembr|avis|quer|precis)\w*\b(?! (?:me )?esquec)"
)


_BILL_OF = re.compile(
    r"\b(?:luz|energia|agua|gas|internet|telefone|celular|condominio|juros|multa|anuidade|escola"
    r"|faculdade|seguro)\b"
)
_BANK = re.compile(
    r"\b(?:cartao|cartoes|credito|nubank|itau|inter|bradesco|santander|caixa|c6|banco|visa"
    r"|master\w*|elo|picpay|xp|btg|neon|will)\b"
)
_CARD_PAID = re.compile(r"\bfatura\b|\bpag\w+ (?:o |meu |do )*cartao\b")


def _is_chore(said: str) -> bool:
    """ "Preciso trocar a lente a cada 15 dias" é tarefa; "quero correr 2x por semana", hábito."""
    text = plain(said)
    need = re.search(r"\b(?:preciso|tenho (?:que|de)|me lembr\w+|a cada \w+)\b", text)
    wish = re.search(r"\b(?:quero|queria|gostaria|comecar|habito|rotina|meta)\b", text)
    return bool(need) and not wish


def _is_invoice(description: str, said: str) -> bool:
    """O pagamento do cartão inteiro, e não a fatura da luz nem um "mercado no cartão"."""
    what = plain(description)
    if _BILL_OF.search(what) or not _CARD_PAID.search(f"{what} {plain(said)}"):
        return False
    rest = re.sub(r"\b(?:pagamento|fatura|total|mes|d[aeo]|[oa])\b", " ", what).split()
    return not rest or bool(_BANK.match(rest[0]))


_SOME = "|".join(word for word in NUMBER_WORDS if word not in ("um", "uma"))
_HOUR_SAID = re.compile(rf"\d|\b(?:meio dia|meio-dia|meia|{_SOME})\b")


_MISSED = re.compile(
    r"\bfalt(?:ei|ou|ar|ando|as?)\b|\bnao (?:\w+ ){0,3}(?:fui|ir|vou)\b"
    r"|\b(?:perdi|matei|cabulei|pulei)\b"
)


def mistake_in(
    args: BaseModel, now: datetime, said: str = "", earlier: Iterable[str] = ()
) -> str | None:
    """Erro certo, que a IA deve corrigir antes de executar. "Quinta gastei 60" é a que passou."""
    denied = _told(args, said) is Told.no
    if denied and isinstance(args, PayBillArgs):
        return (
            "a conta ainda NÃO foi paga, e não há pagamento a registrar. Se a pessoa disse quando"
            " vai pagar, crie uma tarefa com esse dia; senão, só responda, sem dizer que anotou"
        )
    if denied:
        return (
            "a pessoa disse que NÃO fez, e não há nada a registrar. Responda numa frase leve, sem"
            " cobrar e sem dizer que anotou"
        )
    if isinstance(args, NewHabitArgs) and said and _is_chore(said):
        return (
            "isso é uma tarefa que se repete, e não um hábito: use tarefas_add com repeat, nas"
            " palavras da pessoa"
        )
    if type(args) is NewBillArgs and said and not _says_day(args.day, [said, *earlier], now.date()):
        return "a pessoa não disse o dia do vencimento. Pergunte, sem cadastrar nada"
    if (
        isinstance(args, AbsenceArgs)
        and args.missed
        and said
        and not any(_MISSED.search(plain(text)) for text in (said, *earlier))
    ):
        return (
            "a pessoa não disse que faltou. Se ela só contou que o dia tem aula, isso muda o modo:"
            " use rotina_modo"
        )
    if isinstance(args, AbsenceArgs) and (wrong := _other_absence(args, said, now.date())):
        return wrong
    if isinstance(args, RemindArgs) and args.time is None and not _STOP.search(plain(said)):
        return "sem hora, isto DESLIGA o aviso. Pergunte a que horas, se a pessoa quer ser avisada"
    if (
        isinstance(args, RemindArgs)
        and args.time
        and said
        # "Às sete e meia" a regra não sabe ler: quem confere é a pessoa, no cartão.
        and not any(_HOUR_SAID.search(plain(text)) for text in (said, *earlier))
    ):
        return "a pessoa não disse a que horas. Pergunte a hora do aviso, sem propor nada"
    if isinstance(args, ChooseModeArgs) and args.date is None and _another_day(said, now.date()):
        return "a pessoa falou de outro dia. Chame de novo com date, e until se for um período"
    if (
        isinstance(args, InvestmentMoveArgs)
        and _CORRECTS.search(plain(said))
        and any(amounts_in(text) for text in earlier)
    ):
        return "a pessoa está corrigindo o anterior: use investimentos_corrigir_movimento"
    if isinstance(args, AddTransactionArgs) and args.date and args.date > now.date():
        return (
            f"{args.date.isoformat()} ainda não chegou. Se o dinheiro já foi gasto ou recebido, "
            "chame de novo com a data passada; se ainda vai acontecer, crie uma tarefa"
        )
    if isinstance(args, AddTransactionArgs) and _is_invoice(args.description, said):
        return (
            "o total da fatura não é um gasto novo: as compras dela já contam uma a uma. Não"
            " registre. Diga isso e ofereça trazer o arquivo da fatura em Dinheiro"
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
    r"\b(aumentei|reduzi|troquei|corrigi|cadastrei|adiei|coloquei"
    r"|configurei|defini|salvei|guardei|esqueci)\b|"
    r"\b(anotei|registrei|adicionei|criei|lancei|marquei|conclu[ií]|editei|mudei|alterei|atualizei"
    r"|apaguei|removi|exclu[ií]|abri|agendei|cancelei|desmarquei|remarquei)\b"
    # "Registrado." no começo da frase é promessa; "a tarefa concluída ontem" é só consulta.
    r"|(?:^|[.!?]\s+|\b(?:beleza|certo|ok|pronto|boa|perfeito)[,!]?\s+)(feito|anotad[oa]|registrad[oa]|adicionad[oa]|criad[oa]|lançad[oa]"
    r"|marcad[oa]|conclu[ií]d[oa]|editad[oa]|alterad[oa]|apagad[oa]|removid[oa]|agendad[oa]|cancelad[oa]|desmarcad[oa]|remarcad[oa])\b",
    re.IGNORECASE,
)
# "O cinema de amanhã foi cancelado." Só estes: "foi registrado ontem" pode ser uma consulta.
_SAYS_GONE = re.compile(
    r"(?:\b(?:foi|foram|est[áa]|ficou) |^(?:ok|pronto|certo|beleza|feito)\b[^.!?]*\b)"
    r"(?:cancelad|desmarcad|remarcad|apagad|removid|exclu[ií]d)[oa]s?\b(?![^.!]*\?)",
    re.IGNORECASE,
)
# Quem perguntou "o cinema foi cancelado?" pode ouvir que foi; quem pediu "cancela", não.
_ASKS_CHANGE = re.compile(
    r"\b(?:cancel(?:a|e|ar)|desmar(?:ca|que|car)|remar(?:ca|que|car)|apag(?:a|ue|ar)|tir(?:a|e|ar)"
    r"|remov(?:e|a|er)|exclu(?:i|a|ir)|mud(?:a|e|ar)|adi(?:a|e|ar)|pass(?:a|e|ar))\b"
)
# "Não cancelei nada" não diz que cancelou.
_DENIAL = re.compile(r"\b(?:n[ãa]o|nem|nunca)\b(?:(?! e | mas )[^.!?,;:])*", re.IGNORECASE)
# "Pronto, tarefas movidas para amanhã": com o cartão aberto, nada disso aconteceu.
_SAYS_CHANGED = re.compile(
    r"^(?:pronto|feito)\b|\b(?:movid|alterad|mudad|atualizad|definid|ajustad|trocad|removid|apagad"
    r"|exclu[ií]d|cancelad|desmarcad|remarcad|adiad|conclu[ií]d|corrigid|adicionad|anotad|registrad"
    r"|criad|lan[çc]ad)[oa]s?\b",
    re.IGNORECASE,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
# "Vou criar o lembrete agora." e nada mais. Com pergunta na frase, é conversa.
_PROMISES = re.compile(
    r"\bvou (criar|anotar|registrar|marcar|adicionar|lançar|mudar|colocar|p[ôo]r|ativar|trocar"
    r"|deixar|configurar|definir|ajustar)\b[^?]*$",
    re.IGNORECASE,
)
# "Já está na lista de concluídas." Só vale para quem consultou ou mudou algo nesta resposta.
_SAYS_ALREADY = re.compile(
    r"\bj[áa]\s+(est[áa]|foi|ficou|consta|aparece)\b[^.!?]*\b(conclu[ií]d|registrad)[oa]s?\b[^?]*$",
    re.IGNORECASE,
)
_CARD = re.compile(r"\bcart[ãa]o\b|\bseu ok\b", re.IGNORECASE)
_SAYS_WAITING = re.compile(
    r"\b(aguard\w+|esper\w+|preciso d\w+|falt\w+)\b[^.!?]*\b(ok|aprova\w+|confirma\w+)\b",
    re.IGNORECASE,
)


def says_done(reply: str) -> bool:
    said = _DENIAL.sub(" ", reply)
    return any(rule.search(said) for rule in (_SAYS_DONE, _SAYS_GONE, _SAYS_ALREADY))


_INSIDES = re.compile(
    r"\b(?:cham|us|precis|execut|acion)\w* (?:\w+ ){0,3}ferramentas?\b|\bnenhuma ferramenta\b"
    r"|\bferramenta [a-z]+_[a-z_]+",
    re.IGNORECASE,
)


def without_insides(reply: str) -> str:
    """Sem as frases sobre o funcionamento da IA: "não chamei nenhuma ferramenta"."""
    kept = [part for part in _SENTENCE.split(reply) if not _INSIDES.search(part)]
    return " ".join(kept) or ("Certo." if reply.strip() else "")


# "Você gastou R$ 40 em 1 gasto registrado" responde uma pergunta, e não diz que fez algo.
_INFORMS = re.compile(
    r"\bvocê (?:tem|gastou|recebeu|está|ainda|já)\b|\b(?:vence|sobram?|restam?|faltam|são)\b",
    re.IGNORECASE,
)


def without_claims(reply: str) -> str:
    """A resposta sem as frases que dizem ter feito, para quando tudo ainda espera o ok."""
    kept: list[str] = []
    for part in _SENTENCE.split(reply):
        if _INFORMS.search(part):
            part = re.sub(r"^(?:pronto|feito)[,:]? ", "", part, flags=re.IGNORECASE)
            part = part[:1].upper() + part[1:]
            if not says_done(part):
                kept.append(part)
        elif part.endswith("?") or not (says_done(part) or _SAYS_CHANGED.search(part)):
            kept.append(part)
    return " ".join(kept)


def says_waiting(reply: str) -> bool:
    return bool(_SAYS_WAITING.search(reply) or _CARD.search(reply))


WAITS_OK = "que espera o ok"


def false_claim(
    reply: str, *, changed: bool, proposed: bool, looked: bool = False, said: str | None = None
) -> str | None:
    """O que a resposta diz ter feito sem ter feito, ou None. Pergunta não é afirmação.

    `looked`: alguma ferramenta rodou, então "já está concluída" pode ter vindo dela. `said`: o que
    a pessoa escreveu; sem pedido de mudança, "foi cancelado" é só a resposta de uma consulta.
    """
    if proposed:
        return None
    if _SAYS_WAITING.search(reply):
        return WAITS_OK
    reply = _DENIAL.sub(" ", reply)
    if not changed and (_SAYS_DONE.search(reply) or _PROMISES.search(reply)):
        return "que fez a mudança"
    asked = said is None or _ASKS_CHANGE.search(plain(said))
    if not changed and asked and _SAYS_GONE.search(reply):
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


# "Cancela o compromisso de amanhã": aponta o item sem dizer o nome dele.
_ITEM = {"compromisso", "compromissos", "evento", "eventos", "tarefa", "tarefas", "lembrete"}
_ABOUT = (
    _EMPTY
    | _ITEM
    | {
        "cancela",
        "cancelar",
        "cancele",
        "desmarca",
        "desmarcar",
        "desmarque",
        "adia",
        "adiar",
        "muda",
        "mudar",
        "agenda",
        "favor",
        "manha",
        "tarde",
        "noite",
        "semana",
        "terca",
        "quarta",
        "quinta",
        "sexta",
        "feira",
        "sabado",
        "domingo",
        "jarvis",
        "tenho",
        "marcado",
        "pra",
        "pro",
        "remarca",
        "remarcar",
        "remarque",
        "passa",
        "passar",
        "passe",
        "vou",
        "nao",
        "depois",
        "antes",
        "outra",
        "outro",
        "proxima",
        "proximo",
        "dia",
        "hora",
        "horas",
        "quero",
        "preciso",
        "pode",
    }
    | {plain(month) for month in MONTHS}
)


def _unnamed(text: str) -> bool:
    words = {w for w in re.findall(r"\w{3,}", plain(text))}
    named = words & _ITEM or ("o que eu tenho" in plain(text) and _ASKS_CHANGE.search(plain(text)))
    # "O que tenho amanhã?", "cancela": é o que acabou de aparecer.
    bare = _ASKS_CHANGE.search(plain(text))
    return bool(named or bare) and words <= _ABOUT


def _stems(text: str) -> set[str]:
    """O começo das palavras que dizem algo: "Ligar" e "liguei" viram "lig"."""
    return {w[:3] for w in re.findall(r"\w{3,}", plain(text)) if w not in _EMPTY}


def unrelated(target: str, user_texts: Iterable[str]) -> bool:
    """A pessoa não falou desse item? "Já almocei" não conclui "Ligar para o dentista"."""
    user_texts = list(user_texts)
    said = " ".join(user_texts)
    if user_texts and _unnamed(user_texts[0]):  # só a frase de agora
        return False
    return not _POINTS.search(plain(said)) and not (_stems(said) & _stems(target))


# "Passar no mercado" é uma tarefa; "passa o dentista pra sexta" muda uma.
_MOVES = re.compile(
    r"\b(?:mud[ae]r?|adi[ae]r?|pass[ae]|remar(?:ca|que|car)|empurr[ae]r?"
    r"|(?:mudou|mudaram|adiou|adiaram|remarcou|remarcaram))\b"
)
_ENDS = re.compile(
    r"\b(?:apag|remov|exclu|tir[ae]|cancel|delet|risc|nao exist|nao teve|fiz|feit|pront|conclu"
    r"|termin|ja )\w*"
)


def meant_to_move(
    action: str, args: BaseModel, said: str, open_tasks: Iterable[tuple[int, str]]
) -> str | None:
    """ "Muda o dentista pra amanhã" edita a tarefa que existe: nem cria outra, nem conclui a
    antiga."""
    text = plain(said)
    if not _MOVES.search(text):
        return None
    if isinstance(args, TaskIdArgs) and action in ("feito", "remover"):
        title = next((title for number, title in open_tasks if number == args.id), "")
        for part in re.split(r"[,.;]| e | mas ", text):  # o pedaço que muda fala desta tarefa?
            if _MOVES.search(part) and not _ENDS.search(part) and _stems(part) & _stems(title):
                return (
                    "a pessoa pediu para mudar essa tarefa, e não para concluir ou apagar. Use"
                    " tarefas_editar"
                )
        return None
    if not isinstance(args, AddTaskArgs):
        return None
    same = _stems(args.title) & _stems(said)
    for number, title in open_tasks:
        if same & _stems(title):
            return (
                f"já existe a tarefa #{number}, {title}. Para mudar o dia ou a hora dela, use"
                " tarefas_editar com esse id. Se for mesmo outra tarefa, repita a chamada"
            )
    return None


_CORRECTS = re.compile(
    r"\b(?:na verdade[^,.;]*\d|me enganei|me confundi|errei|corrig\w+"
    r"|nao,? foi (?:r\$ ?)?\d|e nao (?:r\$ ?)?\d)"
)


def meant_to_correct(
    action: str, args: BaseModel, said: str, recent: Iterable[tuple[int, str]]
) -> str | None:
    """ "Na verdade foi 35" muda o gasto de antes, em vez de lançar outro."""
    text = plain(said)
    again = re.search(r"\b(?:de novo|tambem|outr[oa]|mais um)\b", text)
    if not _CORRECTS.search(text) or _ENDS.search(text) or again:
        return None
    use = "use financas_editar com o id dele e só o valor novo"
    if action == "remover" and amounts_in(said):
        return f"a pessoa está corrigindo um lançamento, e não apagando: {use}"
    if not isinstance(args, AddTransactionArgs):
        return None
    for number, description in recent:
        if _stems(args.description) & _stems(description):
            return f"a pessoa está corrigindo o lançamento #{number}, {description}: {use}"
    if not _BOUGHT.search(text):
        return (
            "a pessoa está corrigindo algo, e nenhum gasto do mês tem esse nome. Se for um"
            " investimento, use investimentos_corrigir_movimento; senão, pergunte qual é"
        )
    return None


_BOUGHT = re.compile(r"\b(?:gastei|paguei|comprei|recebi|ganhei|vendi)\b")
_MONEY_ITEM = {"gasto", "gastos", "lancamento", "compra", "despesa", "receita", "valor"}


def unrelated_money(target: str, said: str) -> bool:
    """ "O almoço foi 35 e não 40" não pode mudar o cinema. Vale o nome, a categoria, o valor de
    antes ou apontar ("apaga o último gasto")."""
    text = plain(said)
    if not set(re.findall(r"\w{4,}", text)) - _MONEY_ITEM - _ABOUT:
        return False
    points = _POINTS.search(re.sub(r"\d", " ", text)) or target.split(" ")[0] in text.split()
    price = amounts_in(target.partition("R$")[2].strip().split(" ")[0])
    same = points or _stems(said) & _stems(target) or amounts_in(said) & price
    kinds = {guess_category(word) for word in re.findall(r"\w{4,}", text)} - {DEFAULT_CATEGORY}
    return not same and not any(plain(f"({kind})") in plain(target) for kind in kinds)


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


_ALL = r"(?:tudo|todos|todas|os dois|as duas)"
_YES_ALL = re.compile(
    rf"(?:(?:sim|ok|pode|aprova|aprovo|aprovar|confirma|confirmo)(?: (?:para|pra))? )+{_ALL}"
)
_NO_ALL = re.compile(rf"(?:(?:nao|recusa|recuso|recusar|cancela)(?: (?:para|pra))? )+{_ALL}")


def answer_to_all(text: str) -> bool | None:
    """ "Aprova tudo" ou "recusa todos", sem mais nada. Um "sim" seco com vários cartões não diz
    qual, e apagar o errado não tem volta."""
    words = " ".join(re.sub(r"[^\w\s]", " ", plain(text)).split())
    if _YES_ALL.fullmatch(words):
        return True
    return False if _NO_ALL.fullmatch(words) else None


_ASKS_PLAN = re.compile(
    r"\b(?:organiz|planej|arrum)\w*\b.{0,20}\b(?:dia|manha|tarde|noite|amanha)\b"
    r"|\bencaix\w+\b.{0,30}\b(?:taref\w+|habito\w*|dia)\b"
)
_ASKS_STUDY = re.compile(
    r"\b(?:mont|prepar|faz|faca|cri|organiz|planej|quero|preciso)\w*\b.{0,30}"
    r"\b(?:planos?|cronograma|semana|meus?|os) (?:de )?estud(?:o|os|ar)\b"
)
_PLAN_HOUR = re.compile(r"\b\d{1,2}(?::\d{2}|h(?:\d{2})?)\b")


def asks_study(said: str) -> bool:
    return bool(_ASKS_STUDY.search(plain(said)))


def invented_plan(reply: str, said: str) -> bool:
    """Um plano para o dia da pessoa sem ter consultado nada: ela seguiria um dia que não leva em
    conta a agenda dela. Perguntar "o de hoje ou o de amanhã?" pode."""
    if not (_ASKS_PLAN.search(plain(said)) or asks_study(said)):
        return False
    return "?" not in reply or len(_PLAN_HOUR.findall(reply)) >= 2


# "Anota aí", "me lembra": pedidos de gravar, no começo da mensagem.
_ASKS_RUNWAY = re.compile(
    r"\bquant(?:o tempo|os (?:meses|anos))\b.{0,60}"
    r"\b(?:viv\w+|dur\w+|aguent\w+|segur\w+|me mant\w+|guardad[oa]s?|guardei|reserva)\b"
    r"|\bate quando\b.{0,40}\b(?:dinheiro|reserva|guardad[oa]s?)\b"
)
# "Quanto custa um mês?" não é uma duração.
_SO_LONG = re.compile(rf"\b(\d{{1,3}}|{_SOME})(?:[.,](\d+))? (mes|meses|anos?)\b")


def _durations(text: str) -> set[tuple[int, str]]:
    """ "4,2 meses" vale como 4 ou como 5: dizer "uns 4 meses" ou "quase 5" não é inventar."""
    found: set[tuple[int, str]] = set()
    for count, rest, unit in _SO_LONG.findall(plain(text)):
        whole = _count(count)
        found |= {(n, unit[0]) for n in (whole, whole + bool(int(rest or 0)))}
    return found


def invented_runway(reply: str, said: str, heard: Iterable[str]) -> bool:
    """Por quantos meses o dinheiro dura, com um número que nenhuma consulta devolveu (`heard`): a
    pessoa decidiria com isso."""
    if not _ASKS_RUNWAY.search(plain(said)):
        return False
    known = _durations(" . ".join([said, *heard]))
    told = _SO_LONG.findall(plain(reply))
    return any((_count(count), unit[0]) not in known for count, _, unit in told)


_NOTE_IT = re.compile(
    r"^(?:jarvis,? )?(?:anot[ae]|registr[ae]|lanc[ae]|cri[ae]|adicion[ae]|me (?:lembr|avis)[ae])\b"
)
_SPENT = re.compile(r"\b(?:gastei|paguei|comprei|recebi)\b")
_LONG_AGO = re.compile(
    r"\b(?:ano|mes|semana) passad[ao]\b|\bantigamente\b|\buma vez\b|\bquando eu\b"
)


def unrecorded(reply: str, said: str, habits: Iterable[str]) -> bool:
    """A pessoa contou algo que o Jarvis anota, e a resposta seguiu a conversa sem anotar nem dizer
    que não anotou. Ela acharia que está guardado."""
    text = plain(said)
    if "?" in said or "?" in reply or _DENIAL.search(reply) or _LONG_AGO.search(text):
        return False
    if _NOTE_IT.search(text) or (_SPENT.search(text) and amounts_in(said)):
        return True
    return any(mentions(said, name) and told(said, name) is Told.yes for name in habits)


# Estas apontam para algo que já existe, e outras travas conferem se é o item certo.
_KNOWN_ITEM = (CheckinArgs, PayBillArgs, RemindArgs)
_LABELS = {"category", "kind", "repeat", "tags"}
_CONSENT = re.compile(r"^(?:sim|pode|ok|quero|isso|claro|por favor|faz|faca|manda)\b")


def _subjects(text: str) -> set[str]:
    words = re.findall(r"[a-z]{4,}", plain(text))
    return {w[:5] for w in words if w not in _EMPTY}


def came_from_outside(
    args: BaseModel, user_texts: Iterable[str], outside: Iterable[str], last_reply: str = ""
) -> bool:
    """O que a IA quer gravar veio do que OUTRA pessoa escreveu, como o título de um convite, e
    nada disso está no que a pessoa disse. Um convite não dá ordens."""
    if isinstance(args, _KNOWN_ITEM):
        return False
    values = args.model_dump(mode="json", exclude_unset=True)
    text = " ".join(v for k, v in values.items() if isinstance(v, str) and k not in _LABELS)
    wanted, said = _subjects(text), list(user_texts)
    if said and _CONSENT.search(plain(said[0])):  # respondeu ao que leu na tela
        said.append(last_reply)
    if wanted & _subjects(" ".join(said)):
        return False
    return bool(wanted & _subjects(" ".join(outside)))
