"""Confere a fatura: o que explica a diferença para o banco e que parcela esperada não veio."""

from collections.abc import Sequence
from itertools import combinations

from jarvis.modules.cards.models import ItemKind, StoredItem
from jarvis.modules.finance.money import format_brl

type Items = Sequence[StoredItem]

_OUTSIDE = (ItemKind.previous, ItemKind.payment)  # aparecem na fatura, mas não entram no total
_TOGETHER = 3  # com mais linhas somadas, qualquer diferença "bate" por acaso
_MANY = 12
_SHOWN = 3
_ROUNDING = 2  # a última parcela pode ter um ou dois centavos a mais


def _label(item: StoredItem) -> str:
    return f"“{item.title}” ({item.date:%d/%m}, {format_brl(item.amount_cents)})"


def _adding_up(items: Items, gap: int) -> Items:
    """O menor grupo de linhas que soma exatamente a diferença."""
    for size in range(1, _TOGETHER + 1):
        for group in combinations(items[:_MANY], size):
            if sum(i.amount_cents for i in group) == gap:
                return group
    return ()


def missing_plans(before: Items, items: Items) -> list[StoredItem]:
    """As parcelas da fatura do mês anterior que deviam continuar nesta. O nome do lugar pode mudar
    entre o PDF e o CSV: o mesmo valor também serve."""
    left = [i for i in items if i.installment and i.installments]
    missing: list[StoredItem] = []
    for old in before:
        if not old.installment or not old.installments or old.kind is ItemKind.aside:
            continue
        if old.installment >= old.installments:
            continue
        following = [
            i
            for i in left
            if (i.installment, i.installments) == (old.installment + 1, old.installments)
        ]
        same_place = [i for i in following if i.merchant == old.merchant]
        same_value = [i for i in following if abs(i.amount_cents - old.amount_cents) <= _ROUNDING]
        both = [i for i in same_place if i in same_value]
        if found := next(iter(both or same_place or same_value), None):
            left.remove(found)
        else:
            missing.append(old.model_copy(update={"installment": old.installment + 1}))
    return missing


def plan_label(item: StoredItem) -> str:
    return f"{item.name} {item.installment}/{item.installments}"


def clues(items: Items, missing: Items, pending: int, gap: int) -> list[str]:
    """De onde pode vir `gap`, o que o banco cobra menos a soma do arquivo. São pistas: quem
    confirma é a pessoa."""
    if gap == 0:
        return []
    found: list[str] = []
    if gap == pending:
        found.append(f"É o que ficou do mês anterior: {format_brl(pending)}.")
    elif group := _adding_up([i for i in items if i.kind in _OUTSIDE], gap):
        found.append(f"É o que o Jarvis deixa fora do total: {', '.join(map(_label, group))}.")
    if group := _adding_up(missing, gap):
        names = ", ".join(map(plan_label, group))
        found.append(f"É o valor do que era esperado e não veio no arquivo: {names}.")
    inside = [i for i in items if i.kind not in _OUTSIDE]
    found += [
        f"É o valor de {_label(i)}: o banco pode não ter contado essa linha neste total."
        for i in inside
        if i.amount_cents == -gap
    ][:_SHOWN]
    found += [
        f"É o dobro de {_label(i)}: pode ser um estorno lido como compra, ou o contrário."
        for i in inside
        if 2 * i.amount_cents == -gap
    ][:_SHOWN]
    return found
