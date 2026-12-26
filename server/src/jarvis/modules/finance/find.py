"""Quanto foi gasto com algo, somado aqui: a IA erra conta de cabeça."""

import re
from collections import defaultdict
from datetime import date, timedelta

from jarvis.core.dates import MONTHS
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.core.text import plain
from jarvis.modules.finance.models import (
    DEFAULT_CATEGORY,
    STARTER_CATEGORIES,
    FindArgs,
    Found,
    Kind,
    MonthTotal,
    PlaceTotal,
    Transaction,
)
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.places import guess_category, merchant_of, place_key
from jarvis.modules.finance.repository import TransactionRepository

YEAR = 12  # meses, se a pessoa não disser
LONGEST = 120
PLACES = 5
SHOWN = 100
TOLD = 8  # lançamentos que a IA lê
_SPLIT = re.compile(r"[^a-z0-9]+")
_PART = re.compile(r"\s*\(\d+/\d+\)$")
_BACK = "estorno: "  # como a fatura escreve
_SMALL = {"de", "do", "da", "dos", "das", "no", "na", "em", "com", "o", "a", "os", "as", "e"}


# "Quanto gasto por mês?" chega como text="gastos": é tudo, e não um lugar com esse nome.
# "Dia" e "Total" sozinhos são um mercado e um posto.
_ALL = {
    *("tudo", "todo", "toda", "gasto", "despesa", "receita", "dinheiro"),
    *("mes", "mensal", "mensai", "media"),
}
_AROUND = {"total", "geral", "dia", "ano", "por", "meu", "minha", "cada"}
# "Gastos com uber" procura "uber".
_ABOUT = re.compile(
    r"^(?:(?:os|as|meus|minhas|todos|todas)\s+)*(?:gastos?|despesas?|receitas?)"
    r"\s+(?:com|em|de|d[ao]s?|n[ao]s?)\s+(?=\S)",
    re.IGNORECASE,
)
_QUOTED = re.compile(r"^[\"“](.+)[\"”]$")


def _shop(item: Transaction) -> str:
    """O nome sem o "(2/3)" da parcela."""
    return _PART.sub("", item.description)


def _shift(month: str, by: int) -> str:
    index = int(month[:4]) * 12 + int(month[5:]) - 1 + by
    return f"{index // 12:04}-{index % 12 + 1:02}"


def _name(month: str) -> str:
    return f"{MONTHS[int(month[5:]) - 1]} de {month[:4]}"


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


def _words(text: str) -> list[str]:
    """ "as farmácias" → ["farmacia"]."""
    return [_stem(w) for w in _SPLIT.split(plain(text)) if w and w not in _SMALL]


def _means_all(text: str) -> bool:
    words = set(_words(text))
    return bool(words & _ALL) and words <= _ALL | _AROUND


def _same_place(text: str, description: str) -> bool:
    """Igual, palavra por palavra ou pelo nome da loja: "uber" é "Uber Trip", não "Uberlândia"."""
    words, there = _words(text), _words(description)
    key = place_key(text)  # "mercado livre" e "MERCADOLIVRE*LOJA"
    shop = place_key(description)
    return bool(words) and (
        set(words) <= set(there) or key == shop or (len(key) > 5 and key in shop)
    )


def says(text: str, description: str) -> bool:
    """O lançamento é disto? Mais rígido que uma busca, porque vai virar uma soma: as palavras
    curtas precisam ser iguais ("bar" não é "barbearia"), e as outras, o começo de uma palavra."""
    words, there = _words(text), _words(description)
    if words and all(any(t == w or (len(w) > 3 and t.startswith(w)) for t in there) for w in words):
        return True
    return _same_place(text, description)


def _only(place: str, items: list[Transaction]) -> list[Transaction]:
    """Um lugar da lista "Onde mais", entre aspas: só ele, e não os de nome parecido."""
    keys = {place_key(place)}
    keys |= {
        place_key(i.description) for i in items if plain(merchant_of(_shop(i))[1]) == plain(place)
    }
    return [i for i in items if place_key(i.description) in keys]


def _about(text: str, items: list[Transaction]) -> list[Transaction]:
    """Os que são disto; os que só começam igual entram se não houver nenhum exato."""
    exact = [i for i in items if _same_place(text, i.description)]
    return exact or [i for i in items if says(text, i.description)]


def _category(repo: TransactionRepository, text: str | None) -> str | None:
    """Quem diz "mercado" quer a categoria, e não o Mercado Livre."""
    names = [*repo.categories(), *STARTER_CATEGORIES]
    return next((c for c in names if text and _words(c) == _words(text)), None)


def _average(months: list[MonthTotal], now: str, first: date | None) -> int | None:
    """Só os meses inteiros em que a pessoa já anotava: o atual ainda não acabou."""
    since = f"{first:%Y-%m}" if first else now
    if first and first.day > 5:
        since = _shift(since, 1)
    whole = [m.total_cents for m in months if since <= m.month < now]
    return round(sum(whole) / len(whole)) if len(whole) >= 2 else None


def find(ctx: Context, args: FindArgs) -> Found:
    repo, now = TransactionRepository(ctx.db), f"{ctx.today:%Y-%m}"
    end = args.end or max(now, args.start or now)
    start = args.start or _shift(end, 1 - YEAR)
    if start > end:
        raise JarvisError("O primeiro mês precisa vir antes do último.")
    if _shift(start, LONGEST) <= end:
        raise JarvisError("São meses demais: escolha até dez anos.")
    text = (args.text or "").strip() or None
    quoted = _QUOTED.match(text or "")
    if quoted:
        text = quoted[1]
    elif text:
        text = _ABOUT.sub("", text)
    category = None if quoted else _category(repo, text)
    found = list(repo.between(start, end))
    if text and quoted:
        found = _only(text, found)
    elif text and category:
        inside = [i for i in found if plain(i.category) == plain(category)]
        if not any(i.kind is args.kind for i in inside) and (
            named := [i for i in _about(text, found) if i.kind is args.kind]
        ):  # a receita "Salário" guardada em "outros"
            inside, category = named, None
        found = inside
    elif text and _means_all(text):
        text = None
    elif text:
        found = _about(text, found)
    items = [item for item in found if item.kind is args.kind]
    refunds = [i for i in found if i.kind is Kind.income and plain(i.description).startswith(_BACK)]
    totals: dict[str, int] = defaultdict(int)
    places: dict[str, list[Transaction]] = defaultdict(list)
    for item in items:
        totals[f"{item.date:%Y-%m}"] += item.amount_cents
        places[place_key(item.description)].append(item)
    months = [MonthTotal(month=start, total_cents=totals[start])]
    while months[-1].month < end:
        month = _shift(months[-1].month, 1)
        months.append(MonthTotal(month=month, total_cents=totals[month]))
    ranked = sorted(
        (
            PlaceTotal(
                name=merchant_of(_shop(group[0]))[1],
                count=len(group),
                total_cents=sum(i.amount_cents for i in group),
            )
            for group in places.values()
        ),
        key=lambda place: -place.total_cents,
    )
    return Found(
        text=text,
        category=category,
        kind=args.kind,
        start=start,
        end=end,
        total_cents=sum(totals.values()),
        count=len(items),
        refunds_cents=sum(i.amount_cents for i in refunds) if args.kind is Kind.expense else 0,
        average_cents=_average(months, now, repo.first_day()),
        months=months,
        places=ranked[:PLACES],
        biggest=max(items, key=lambda i: i.amount_cents, default=None),
        items=items[:SHOWN],
    )


def _days(ctx: Context, data: Found) -> int:
    """Quantos dias do período já passaram desde que a pessoa começou a anotar."""
    first = TransactionRepository(ctx.db).first_day() or ctx.today
    after = date.fromisoformat(f"{_shift(data.end, 1)}-01")
    start = max(first, date.fromisoformat(f"{data.start}-01"))
    return (min(ctx.today + timedelta(days=1), after) - start).days


def _line(item: Transaction) -> str:
    return f"{item.date:%d/%m/%Y} {item.description}: {format_brl(item.amount_cents)}"


def found_text(ctx: Context, data: Found) -> str:
    """O que a IA lê: já somado, com as datas por extenso."""
    what = f"“{data.text}”" if data.text else "tudo"
    if data.category:
        what = f"a categoria {data.category}"
    period = _name(data.start)
    if data.end != data.start:
        period = f"{period} a {_name(data.end)}"
    noun = "Gastos" if data.kind is Kind.expense else "Receitas"
    if not data.items:
        text = f"{noun} com {what}, {period}: nenhum lançamento."
        category = guess_category(data.text or "")
        if data.kind is Kind.expense and not data.category and category != DEFAULT_CATEGORY:
            other = find(ctx, FindArgs(text=category, start=data.start, end=data.end))
            if other.count:
                text += f" Na categoria {category} há {format_brl(other.total_cents)} no período."
        return text
    times = "1 lançamento" if data.count == 1 else f"{data.count} lançamentos"
    lines = [f"{noun} com {what}, {period}: {format_brl(data.total_cents)} em {times}."]
    if data.refunds_cents:
        lines.append(f"Fora do total, voltaram {format_brl(data.refunds_cents)} em estornos.")
    if data.average_cents is not None:
        lines.append(f"Média por mês completo: {format_brl(data.average_cents)}.")
    if data.text is None and (days := _days(ctx, data)) > 1:
        lines.append(
            f"Média por dia: {format_brl(round(data.total_cents / days))}, em {days} dias."
        )
    if len(data.months) > 1:
        spent = [f"{_name(m.month)} {format_brl(m.total_cents)}" for m in data.months]
        lines.append(f"Por mês: {'; '.join(spent)}.")
    if len(data.places) > 1:
        top = [f"{p.name} {format_brl(p.total_cents)} ({p.count}x)" for p in data.places]
        lines.append(f"Onde mais: {'; '.join(top)}.")
    if data.biggest and data.count > 1:
        lines.append(f"O maior: {_line(data.biggest)}.")
    lines.append(f"O último: {_line(data.items[0])}.")
    if data.count > 1:
        lines += ["Os mais novos:", *(f"- {_line(item)}" for item in data.items[:TOLD])]
    return "\n".join(lines)
