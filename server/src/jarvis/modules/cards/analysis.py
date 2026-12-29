"""As contas da fatura: o que foi gasto, o que já está comprometido e o que vale olhar.

Tudo sai de contas simples, sem IA. Os avisos mostram números e deixam a decisão com a pessoa.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from statistics import median

from jarvis.modules.cards.checking import clues, missing_plans, plan_label
from jarvis.modules.cards.models import (
    CardItem,
    Insight,
    InsightGroup,
    InstallmentPlan,
    ItemKind,
    MerchantTotal,
    Statement,
    StoredItem,
    StoredStatement,
    UpcomingMonth,
)
from jarvis.modules.cards.sorting import (
    FEES_CATEGORY,
    SPENDING,
    is_delivery,
    is_late_fee,
    is_still_owed,
)
from jarvis.modules.finance.models import DEFAULT_CATEGORY, CategoryTotal
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.places import is_subscription
from jarvis.modules.planning.plan import month_of, shift

SMALL = 30_00  # compra pequena, em média
SMALL_COUNT = 5
BIG = 100_00
ABOVE_USUAL = 1.3
SAME_TWICE = 15_00  # abaixo disso, dois iguais no mesmo dia são dois cafés
FLEXIBLE = ("lazer", "compras")

type Items = Sequence[StoredItem]


def spent(items: Iterable[StoredItem]) -> int:
    return sum(i.amount_cents for i in items if i.kind in SPENDING)


def billed(items: Iterable[CardItem]) -> int:
    """O que esta fatura cobra: o gasto e também o dinheiro adiantado. O pagamento que aparece nela
    é o da fatura anterior."""
    return sum(i.amount_cents for i in items if i.kind not in (ItemKind.payment, ItemKind.previous))


def pending(items: Items) -> int:
    """O que ficou da fatura anterior. "Valor pendente" já vem sem o que foi pago; "saldo anterior"
    é a fatura inteira, e o pagamento desconta dela."""
    previous = [i for i in items if i.kind is ItemKind.previous]
    owed = sum(i.amount_cents for i in previous if is_still_owed(i))
    whole = sum(i.amount_cents for i in previous if not is_still_owed(i))
    paid = -sum(i.amount_cents for i in items if i.kind is ItemKind.payment)
    return max(0, owed) + max(0, whole - paid)


def total_of(statement: StoredStatement, items: Items) -> int:
    return billed(items) if statement.total_cents is None else statement.total_cents


def by_category(items: Items) -> dict[str, int]:
    totals: dict[str, int] = defaultdict(int)
    for item in items:
        if item.kind in SPENDING:
            totals[item.category] += item.amount_cents
    return dict(sorted(totals.items(), key=lambda pair: (-pair[1], pair[0])))


def by_merchant(items: Items) -> list[MerchantTotal]:
    """Só o que a pessoa pode reclassificar; juros e pagamentos aparecem nos totais."""
    groups: dict[tuple[str, ItemKind], list[StoredItem]] = defaultdict(list)
    for item in items:
        if item.kind in (ItemKind.purchase, ItemKind.loan, ItemKind.aside):
            groups[item.merchant, item.kind].append(item)
    totals = [
        MerchantTotal(
            merchant=merchant,
            # Entre "Loja Boa" e "LOJABOALTDA", o nome com espaços é o que se lê.
            name=max((i.name for i in group), key=lambda name: name.count(" ")),
            kind=kind,
            category=group[0].category,
            count=len(group),
            total_cents=sum(i.amount_cents for i in group),
        )
        for (merchant, kind), group in groups.items()
    ]
    return sorted(totals, key=lambda m: (-m.total_cents, m.name))


def describe(statement: StoredStatement, items: Items, last_month: Items = ()) -> Statement:
    """`last_month`: a fatura do mesmo cartão que venceu no mês anterior."""

    def total(kind: ItemKind) -> int:
        return sum(i.amount_cents for i in items if i.kind is kind)

    return Statement(
        id=statement.id,
        card=statement.card,
        due_date=statement.due_date,
        spent_cents=spent(items),
        total_cents=total_of(statement, items),
        counted_cents=billed(items),
        pending_cents=pending(items),
        checked=statement.checked,
        clues=clues(
            items,
            missing_plans(last_month, items),
            pending(items),
            total_of(statement, items) - billed(items),
        ),
        first_day=min(i.date for i in items),
        last_day=max(i.date for i in items),
        fees_cents=total(ItemKind.fee),
        refunds_cents=-total(ItemKind.refund),
        loan_cents=total(ItemKind.loan),
        aside_cents=total(ItemKind.aside),
        previous_cents=total(ItemKind.previous),
        paid_cents=-total(ItemKind.payment),
        categories=[
            CategoryTotal(category=c, total_cents=t) for c, t in by_category(items).items()
        ],
        merchants=by_merchant(items),
    )


def open_plans(statement: StoredStatement, items: Items) -> list[InstallmentPlan]:
    due = month_of(statement.due_date)
    return [
        InstallmentPlan(
            name=item.name,
            card=statement.card,
            amount_cents=item.amount_cents,
            installment=item.installment,
            installments=item.installments,
            remaining_cents=item.amount_cents * (item.installments - item.installment),
            last_month=shift(due, item.installments - item.installment),
        )
        for item in items
        if item.installment and item.installments and item.installment < item.installments
        if item.kind is not ItemKind.aside  # não é gasto da pessoa: não pesa nos próximos meses
    ]


def upcoming(newest: Sequence[tuple[StoredStatement, Items]], now: str) -> list[UpcomingMonth]:
    """As parcelas que faltam, a partir da fatura mais nova de cada cartão."""
    purchases: dict[str, int] = defaultdict(int)
    loans: dict[str, int] = defaultdict(int)
    count: dict[str, int] = defaultdict(int)
    for statement, items in newest:
        for item in items:
            if not item.installment or not item.installments or item.kind is ItemKind.aside:
                continue
            for step in range(1, item.installments - item.installment + 1):
                month = shift(month_of(statement.due_date), step)
                (loans if item.kind is ItemKind.loan else purchases)[month] += item.amount_cents
                count[month] += 1
    return [
        UpcomingMonth(
            month=month,
            purchases_cents=purchases[month],
            loan_cents=loans[month],
            total_cents=purchases[month] + loans[month],
            count=count[month],
        )
        for month in sorted(count)
        if month >= now
    ]


def _names(items: Iterable[StoredItem], limit: int = 3) -> str:
    names = list(dict.fromkeys(i.name for i in items))
    more = len(names) - limit
    return ", ".join(names[:limit]) + (f" e mais {more}" if more > 0 else "")


def _month(month: str) -> str:
    return f"{month[5:]}/{month[:4]}"


def _late(items: Items) -> Insight | None:
    late = [i for i in items if is_late_fee(i)]
    if not late:
        return None
    total = sum(i.amount_cents for i in late)
    return Insight(
        group=InsightGroup.attention,
        title=f"Atraso custou {format_brl(total)}",
        detail="Multa, juros e IOF. É o gasto mais fácil de zerar: débito automático, ou uma tarefa"
        " com o vencimento.",
        amount_cents=total,
    )


def _debt(items: Items) -> Insight | None:
    previous = sum(i.amount_cents for i in items if i.kind is ItemKind.previous)
    loans = sum(i.amount_cents for i in items if i.kind is ItemKind.loan)
    if previous + loans <= 0:
        return None
    parts = [
        f"{format_brl(cents)} {what}"
        for cents, what in ((previous, "do mês anterior"), (loans, "de dinheiro adiantado"))
        if cents > 0
    ]
    return Insight(
        group=InsightGroup.attention,
        title=f"{format_brl(previous + loans)} não são compras deste mês",
        detail=f"{' e '.join(parts)}. Não é gasto, mas também se paga, e pode ter juros.",
        amount_cents=previous + loans,
    )


def _new_plans(statement: StoredStatement, items: Items) -> Insight | None:
    new = [
        i for i in items if i.installment == 1 and i.installments and i.kind is ItemKind.purchase
    ]
    if not new:
        return None
    total = sum(i.amount_cents * (i.installments or 1) for i in new)
    last = max(shift(month_of(statement.due_date), (i.installments or 1) - 1) for i in new)
    what = "1 parcelamento novo" if len(new) == 1 else f"{len(new)} parcelamentos novos"
    return Insight(
        group=InsightGroup.attention,
        title=f"{what}: {format_brl(total)} no total",
        detail=f"{_names(new)}. A última parcela cai em {_month(last)}.",
        amount_cents=total,
    )


def not_continued(last_month: Items, items: Items) -> Insight | None:
    missing = missing_plans(last_month, items)
    if not missing:
        return None
    total = sum(i.amount_cents for i in missing)
    what = (
        "1 parcela esperada não veio"
        if len(missing) == 1
        else (f"{len(missing)} parcelas esperadas não vieram")
    )
    names = ", ".join(plan_label(i) for i in missing[:3])
    more = f" e mais {len(missing) - 3}" if len(missing) > 3 else ""
    return Insight(
        group=InsightGroup.attention,
        title=f"{what}: {format_brl(total)}",
        detail=f"{names}{more}. Se você antecipou, está certo. Se não, o arquivo pode estar"
        " incompleto.",
        amount_cents=total,
    )


def _big(items: Items) -> Insight | None:
    # Parcelamento e assinatura têm aviso próprio; aqui ficam as compras de uma vez só.
    single = [
        i
        for i in items
        if i.kind is ItemKind.purchase and i.installment is None and not is_subscription(i.title)
    ]
    if len(single) < 5:
        return None
    line = max(BIG, 4 * median(i.amount_cents for i in single))
    big = sorted((i for i in single if i.amount_cents >= line), key=lambda i: -i.amount_cents)
    if not big:
        return None
    total = sum(i.amount_cents for i in big)
    what = "1 compra bem maior" if len(big) == 1 else f"{len(big)} compras bem maiores"
    names = ", ".join(f"{i.name} ({format_brl(i.amount_cents)})" for i in big[:3])
    return Insight(
        group=InsightGroup.attention,
        title=f"{what} que as outras: {format_brl(total)}",
        detail=names + (f" e mais {len(big) - 3}." if len(big) > 3 else "."),
        amount_cents=total,
    )


def _once(items: Items) -> dict[str, StoredItem]:
    """Os lugares que cobraram uma vez só, sem parcela."""
    bought = [i for i in items if i.kind is ItemKind.purchase]
    times = Counter(i.merchant for i in bought)
    return {i.merchant: i for i in bought if times[i.merchant] == 1 and i.installment is None}


def _went_up(items: Items, before: Sequence[Items]) -> Insight | None:
    """Uma assinatura, ou o que cobrava sempre igual, mais cara que na fatura anterior."""
    if not before:
        return None
    now, last = _once(items), _once(before[0])
    older = _once(before[1]) if len(before) > 1 else {}
    risen: list[tuple[StoredItem, int]] = []
    for merchant, item in now.items():
        old = last.get(merchant)
        if old is None:
            continue
        steady = merchant in older and older[merchant].amount_cents == old.amount_cents
        more = item.amount_cents - old.amount_cents
        # Menos de 5% pode ser só o dólar; mais que o dobro é outra compra.
        real = more >= max(1_00, old.amount_cents * 0.05) and more <= old.amount_cents
        if real and (steady or is_subscription(item.title)):
            risen.append((item, old.amount_cents))
    if not risen:
        return None
    risen.sort(key=lambda pair: pair[1] - pair[0].amount_cents)
    total = sum(item.amount_cents - old for item, old in risen)
    what = f"{risen[0][0].name} ficou" if len(risen) == 1 else f"{len(risen)} cobranças ficaram"
    changes = ", ".join(
        f"{item.name} de {format_brl(old)} para {format_brl(item.amount_cents)}"
        for item, old in risen[:3]
    )
    return Insight(
        group=InsightGroup.attention,
        title=f"{what} {format_brl(total)} mais {'cara' if len(risen) == 1 else 'caras'} por mês",
        detail=f"{changes}. Em um ano, {format_brl(total * 12)} a mais.",
        amount_cents=total,
    )


def _twice(items: Items) -> Insight | None:
    """O mesmo lugar, o mesmo valor e o mesmo dia: pode ser engano da maquininha."""
    back = Counter((i.merchant, abs(i.amount_cents)) for i in items if i.kind is ItemKind.refund)
    groups: dict[tuple[str, int, date], list[StoredItem]] = defaultdict(list)
    for i in items:
        if i.kind is ItemKind.purchase and i.installment is None and i.amount_cents >= SAME_TWICE:
            groups[i.merchant, i.amount_cents, i.date].append(i)
    same = [
        group
        for (merchant, cents, _), group in groups.items()
        if len(group) - back[merchant, cents] >= 2
    ]
    if not same:
        return None
    same.sort(key=lambda group: -group[0].amount_cents)
    total = sum(group[0].amount_cents * (len(group) - 1) for group in same)
    listed = ", ".join(
        f"{len(g)} de {format_brl(g[0].amount_cents)} em {g[0].name}, {g[0].date:%d/%m}"
        for g in same[:3]
    )
    return Insight(
        group=InsightGroup.attention,
        title=f"Cobrança repetida? {format_brl(total)}",
        detail=f"{listed}. Se você comprou uma vez só, dá para contestar no app do banco.",
        amount_cents=total,
    )


def _limits(items: Items, budgets: Mapping[str, int]) -> list[Insight]:
    return [
        Insight(
            group=InsightGroup.attention,
            title=f"{category.capitalize()}: {format_brl(total - limit)} acima do limite",
            detail=f"{format_brl(total)} só nesta fatura, para um limite de"
            f" {format_brl(limit)} por mês.",
            amount_cents=total - limit,
        )
        for category, total in by_category(items).items()
        if (limit := budgets.get(category)) is not None and total > limit
    ]


def _above_usual(items: Items, before: Sequence[Items], but: set[str]) -> list[Insight]:
    if len(before) < 2:
        return []  # uma fatura só não diz o que é normal
    past = [by_category(old) for old in before]
    found: list[Insight] = []
    for category, total in by_category(items).items():
        usual = round(sum(p.get(category, 0) for p in past) / len(past))
        if category in but or category in (FEES_CATEGORY, DEFAULT_CATEGORY):
            continue
        if usual > 0 and total >= usual * ABOVE_USUAL and total - usual >= 50_00:
            found.append(
                Insight(
                    group=InsightGroup.attention,
                    title=f"{category.capitalize()}: {format_brl(total - usual)} acima do normal",
                    detail=f"{format_brl(total)} agora; a média das últimas {len(past)} faturas é"
                    f" {format_brl(usual)}.",
                    amount_cents=total - usual,
                )
            )
    return sorted(found, key=lambda i: -i.amount_cents)[:3]


def _review(items: Items, before: Sequence[Items]) -> list[Insight]:
    bought = [i for i in items if i.kind is ItemKind.purchase]
    found: list[Insight] = []

    def add(title: str, detail: str, cents: int) -> None:
        found.append(
            Insight(group=InsightGroup.review, title=title, detail=detail, amount_cents=cents)
        )

    def pick(rule: Callable[[StoredItem], bool]) -> tuple[list[StoredItem], int]:
        chosen = [i for i in bought if rule(i)]
        return chosen, sum(i.amount_cents for i in chosen)

    delivery, total = pick(lambda i: is_delivery(i.merchant))
    if len(delivery) >= 2:
        average = round(total / len(delivery))
        add(
            f"{len(delivery)} pedidos de delivery: {format_brl(total)}",
            f"Média de {format_brl(average)} por pedido. Um a menos por mês são"
            f" {format_brl(average * 12)} em um ano.",
            total,
        )

    last = {(i.merchant, i.amount_cents) for i in before[0]} if before else set[tuple[str, int]]()
    signed, total = pick(
        lambda i: (
            i.installment is None
            and not is_delivery(i.merchant)
            and (is_subscription(i.title) or ((i.merchant, i.amount_cents) in last))
        )
    )
    if signed:
        what = "1 assinatura" if len(signed) == 1 else f"{len(signed)} assinaturas ou repetidos"
        add(
            f"{what}: {format_brl(total)} por mês",
            f"{_names(signed, 5)}. Em um ano, {format_brl(total * 12)}. Ainda usa?",
            total,
        )

    for place in by_merchant(bought):
        average = place.total_cents / place.count
        if place.count >= SMALL_COUNT and average <= SMALL and not is_delivery(place.merchant):
            add(
                f"{place.count} compras pequenas em {place.name}: {format_brl(place.total_cents)}",
                f"Média de {format_brl(round(average))}. Cada uma some na memória; juntas, pesam.",
                place.total_cents,
            )

    flexible, total = pick(lambda i: i.category in FLEXIBLE)
    everything = spent(items)
    if flexible and everything > 0 and total >= everything * 0.15:
        add(
            f"Lazer e compras: {format_brl(total)}",
            f"{round(total * 100 / everything)}% do gasto. Costuma ser a parte mais fácil de adiar"
            " quando o mês aperta.",
            total,
        )
    return found


def insights(
    statement: StoredStatement,
    items: Items,
    before: Sequence[Items],
    budgets: Mapping[str, int],
) -> list[Insight]:
    """`before`: as faturas anteriores do mesmo cartão, da mais nova para a mais antiga."""
    limits = _limits(items, budgets)
    over = {c for c, total in by_category(items).items() if total > budgets.get(c, total)}
    single = [
        _late(items),
        _debt(items),
        _twice(items),
        _went_up(items, before),
        _new_plans(statement, items),
        _big(items),
    ]
    return [
        *(i for i in single if i is not None),
        *limits,
        *_above_usual(items, before, over),
        *_review(items, before),
    ]
