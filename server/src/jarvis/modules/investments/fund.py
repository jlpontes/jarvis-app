"""As contas de um investimento, dia a dia, como um fundo com cotas.

A cota rende nos dias úteis. Aporte compra cotas, retirada vende as mais antigas primeiro, e o saldo
que a pessoa informa corrige o preço da cota: a partir dali, a estimativa recomeça do real.
"""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from jarvis.modules.investments.cdi import is_business_day
from jarvis.modules.investments.models import (
    InvestmentKind,
    Move,
    MoveKind,
    Plan,
    Projection,
)
from jarvis.modules.planning.plan import day_in, month_of, shift

YEAR = 252  # dias úteis
MIN_MEASURE = 10  # dias úteis entre saldos para confiar no rendimento medido
MOST_SHARE = 15_000  # 150% do CDI
PROJECTED_YEARS = (1, 5, 10)


class Cdi:
    """A taxa que valia em cada dia. Antes da primeira conhecida, vale a primeira."""

    def __init__(self, rates: dict[date, int]) -> None:
        self._days = sorted(rates)
        self._rates = [rates[day] for day in self._days]

    @property
    def last(self) -> tuple[date, int] | None:
        return (self._days[-1], self._rates[-1]) if self._days else None

    def on(self, day: date) -> int | None:
        if not self._days:
            return None
        return self._rates[max(0, bisect_right(self._days, day) - 1)]


def daily(annual: float) -> float:
    """13,65% ao ano (1365) → quanto rende num dia útil."""
    return (1 + annual / 10_000) ** (1 / YEAR) - 1


def _in_month(ordered: list[Plan], month: str) -> tuple[date, Plan] | None:
    """O aporte do mês. Trocar o dia no meio dele não dobra nem pula: se o antigo já saiu, o novo
    começa no mês seguinte; se o dia novo já passou, este mês ainda sai no antigo."""
    found: tuple[date, Plan] | None = None
    for plan in ordered:
        day = day_in(month, plan.day)
        if plan.from_date <= day and (found is None or found[0] >= plan.from_date):
            found = day, plan
        elif plan.from_date <= day_in(month, 31) and found and found[0] >= plan.from_date:
            found = found[0], plan
    return found


def automatic(plans: Sequence[Plan], today: date) -> list[Move]:
    """Os aportes de todo mês, até hoje: um por mês, com o valor que valia no dia dele."""
    if not plans:
        return []
    ordered = sorted(plans, key=lambda p: p.from_date)
    moves: list[Move] = []
    month = month_of(ordered[0].from_date)
    while month <= month_of(today):
        found = _in_month(ordered, month)
        if found and found[0] <= today:
            day, plan = found
            for kind, cents in (
                (MoveKind.own, plan.own_cents),
                (MoveKind.company, plan.company_cents),
            ):
                if cents:
                    moves.append(Move(id=None, date=day, kind=kind, amount_cents=cents))
        month = shift(month, 1)
    return moves


@dataclass
class _Lot:
    day: date
    units: float
    cost: float


@dataclass
class Result:
    value: float = 0
    own: int = 0
    company: int = 0
    withdrawn: int = 0
    confirmed: tuple[date, int] | None = None
    tax: float = 0
    real_rate: int | None = None  # medido entre saldos, em centésimos de % do CDI
    # O saldo se a estimativa não tivesse rendido nada desde o último confirmado.
    flat: float = 0
    lots: list[_Lot] = field(default_factory=list[_Lot])

    @property
    def earned(self) -> int:
        return round(self.value) + self.withdrawn - self.own - self.company


def income_tax(gain: float, days: int) -> float:
    """Tabela regressiva da renda fixa."""
    if gain <= 0:
        return 0
    rate = 0.225 if days <= 180 else 0.20 if days <= 360 else 0.175 if days <= 720 else 0.15
    return gain * rate


def simulate(
    kind: InvestmentKind, rate: int | None, moves: Sequence[Move], cdi: Cdi, until: date
) -> Result:
    """O valor em `until`. No mesmo dia vale a ordem de registro, com os automáticos antes."""
    result = Result()
    price = 1.0
    lots = result.lots
    pending = sorted((m for m in moves if m.date <= until), key=lambda m: (m.date, m.id or 0))
    if not pending:
        return result

    def total() -> float:
        return sum(lot.units for lot in lots) * price

    measured_real = measured_cdi = 0.0
    measured_days = 0
    days_between, cdi_between = 0, 0.0  # desde o último saldo: quanto 100% do CDI teria rendido

    def real_share() -> int | None:
        if measured_days < MIN_MEASURE or measured_cdi <= 0:
            return None
        return round(measured_real / measured_cdi * 10_000)

    index = 0
    day = pending[0].date
    while True:
        while index < len(pending) and pending[index].date == day:
            move = pending[index]
            index += 1
            if move.kind is MoveKind.balance:
                now = total()
                real = move.amount_cents
                if result.confirmed is not None:
                    measured_days += days_between
                    measured_real += real - result.flat
                    measured_cdi += cdi_between
                if now > 0 and real > 0:
                    price *= real / now
                else:
                    lots[:] = [_Lot(day, real / price, real)] if real else []
                result.confirmed = (day, real)
                result.flat = real
                days_between, cdi_between = 0, 0.0
            elif move.kind is MoveKind.withdraw:
                result.withdrawn += move.amount_cents
                result.flat -= move.amount_cents
                left = move.amount_cents / price
                while left > 0 and lots:
                    lot = lots[0]
                    taken = min(left, lot.units)
                    lot.cost *= 1 - taken / lot.units
                    lot.units -= taken
                    left -= taken
                    if lot.units <= 1e-9:
                        lots.pop(0)
            else:
                lots.append(_Lot(day, move.amount_cents / price, move.amount_cents))
                result.flat += move.amount_cents
                if move.kind is MoveKind.own:
                    result.own += move.amount_cents
                else:
                    result.company += move.amount_cents
        if day >= until:
            break
        if is_business_day(day):
            today_cdi = cdi.on(day)
            full = daily(today_cdi) if today_cdi else 0.0
            growth = 0.0
            if kind is InvestmentKind.fixed:
                growth = daily(rate) if rate else 0.0
            else:
                growth = full * _share(kind, rate, real_share()) / 10_000
            cdi_between += total() * full
            days_between += 1
            price *= 1 + growth
        day += timedelta(days=1)
    result.value = total()
    result.tax = sum(
        income_tax(lot.units * price - lot.cost, (until - lot.day).days) for lot in lots
    )
    result.real_rate = real_share()
    return result


def _share(kind: InvestmentKind, rate: int | None, real: int | None) -> int:
    """Quanto do CDI usar numa estimativa. A previdência sem taxa segue o que foi medido entre os
    saldos, numa faixa plausível. Fundo e ação sobem e descem: o passado curto não diz nada."""
    if rate is not None:
        return rate
    if kind is InvestmentKind.other or real is None:
        return 0
    return min(max(real, 0), MOST_SHARE)


def annual_growth(
    kind: InvestmentKind, rate: int | None, real: int | None, cdi: int | None
) -> float:
    """Quanto rende por ano na taxa de hoje. 0 quando não dá para saber."""
    if kind is InvestmentKind.fixed:
        return (rate or 0) / 10_000
    share = _share(kind, rate, real)
    if cdi is None:
        return 0
    return (1 + daily(cdi) * share / 10_000) ** YEAR - 1


def project(parts: Sequence[tuple[float, float, int]]) -> list[Projection]:
    """`parts`: (valor de hoje, rendimento por ano, aporte por mês) de cada investimento."""
    found: list[Projection] = []
    for years in PROJECTED_YEARS:
        total = put = 0.0
        for value, growth, monthly in parts:
            month = (1 + growth) ** (1 / 12) - 1
            amount = value
            for _ in range(years * 12):
                amount = amount * (1 + month) + monthly
            total += amount
            put += value + monthly * years * 12
        found.append(Projection(years=years, total_cents=round(total), put_cents=round(put)))
    return found
