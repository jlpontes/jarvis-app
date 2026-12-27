"""A análise dos juros: quanto rende por mês, com o imposto, e ao lado do CDI e da inflação.

Tudo aqui é ESTIMATIVA na taxa de hoje, menos o que os saldos informados já corrigiram.
"""

from datetime import date

from jarvis.modules.investments.fund import Cdi, annual_growth
from jarvis.modules.investments.models import (
    Investment,
    InvestmentKind,
    YieldItem,
    YieldMonth,
    YieldReport,
)

LOWEST_TAX = 0.15  # renda fixa guardada por mais de 2 anos
RENT = (InvestmentKind.cdi, InvestmentKind.fixed)


def _hundredths(value: float) -> int:
    """0,1365 ao ano → 1365."""
    return round(value * 10_000)


def item_yield(item: Investment, cdi: int | None, inflation: int | None) -> YieldItem:
    growth = annual_growth(item.kind, item.rate, item.real_rate, cdi)
    found = YieldItem(
        id=item.id,
        name=item.name,
        kind=item.kind,
        taxed=item.taxed,
        yearly=None,
        yearly_net=None,
        above_inflation=None,
        month_cents=None,
        year_gap_cents=None,
    )
    if growth == 0:  # falta a taxa: não há o que analisar
        return found
    found.yearly = _hundredths(growth)
    found.month_cents = round(item.value_cents * ((1 + growth) ** (1 / 12) - 1))
    # Na previdência, o imposto depende do plano e da tabela escolhida: não dá para supor.
    kept = growth
    if item.kind in RENT:
        kept = growth * (1 - LOWEST_TAX) if item.taxed else growth
        found.yearly_net = _hundredths(kept)
    if inflation is not None:
        found.above_inflation = _hundredths((1 + kept) / (1 + inflation / 10_000) - 1)
    if cdi is not None:
        # Um CDB de 100% do CDI também paga imposto: sem isso, a isenta pareceria pior do que é.
        whole = cdi / 10_000 * ((1 - LOWEST_TAX) if item.kind in RENT else 1)
        found.year_gap_cents = round(item.value_cents * (kept - whole))
    return found


def report(
    items: list[Investment],
    months: list[YieldMonth],
    rates: Cdi,
    inflation: tuple[date, int] | None,
) -> YieldReport:
    cdi = rates.last[1] if rates.last else None
    found = [item_yield(item, cdi, inflation[1] if inflation else None) for item in items]
    return YieldReport(
        items=found,
        month_cents=sum(item.month_cents or 0 for item in found),
        months=months,
        cdi=cdi,
        inflation=inflation[1] if inflation else None,
        inflation_month=f"{inflation[0]:%Y-%m}" if inflation else None,
    )
