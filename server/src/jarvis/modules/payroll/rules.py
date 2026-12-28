"""As contas do salário: hora extra, INSS e imposto de renda na fonte. Sem banco e sem relógio.

Fontes das tabelas de 2026:
- INSS: Portaria Interministerial MPS/MF nº 13, de 09/01/2026 (gov.br/inss).
- Imposto de renda: gov.br/receitafederal, "Tributação de 2026", e Lei nº 15.270/2025.
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from jarvis.core.holidays import holiday

type Bands = tuple[tuple[Decimal, Decimal], ...]


def _d(value: str) -> Decimal:
    return Decimal(value)


@dataclass(frozen=True)
class Table:
    year: int
    inss: Bands  # até quanto, e quanto por cento só dessa faixa
    tax: tuple[tuple[Decimal | None, Decimal, Decimal], ...]  # até, alíquota, parcela a deduzir
    dependent: Decimal
    simplified: Decimal  # troca as outras deduções, quando é maior que elas
    exempt: Decimal  # até este bruto, o imposto é zero
    reduced: Decimal  # até este, a redução diminui aos poucos
    reduction: tuple[Decimal, Decimal]


# Em janeiro saem as tabelas do ano: acrescentar aqui, com a fonte. Até lá vale a última.
TABLES = {
    2026: Table(
        year=2026,
        inss=(
            (_d("1621.00"), _d("0.075")),
            (_d("2902.84"), _d("0.09")),
            (_d("4354.27"), _d("0.12")),
            (_d("8475.55"), _d("0.14")),
        ),
        tax=(
            (_d("2428.80"), _d("0"), _d("0")),
            (_d("2826.65"), _d("0.075"), _d("182.16")),
            (_d("3751.05"), _d("0.15"), _d("394.16")),
            (_d("4664.68"), _d("0.225"), _d("675.49")),
            (None, _d("0.275"), _d("908.73")),
        ),
        dependent=_d("189.59"),
        simplified=_d("607.20"),
        exempt=_d("5000"),
        reduced=_d("7350"),
        reduction=(_d("978.62"), _d("0.133145")),
    )
}


def table_for(year: int) -> Table:
    """A do ano; se ainda não está aqui, a mais próxima que existe."""
    return TABLES[min(TABLES, key=lambda known: (abs(known - year), known))]


def _cents(value: Decimal) -> int:
    return int((value * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _reais(cents: int) -> Decimal:
    return Decimal(cents) / 100


def inss(earned_cents: int, table: Table) -> int:
    earned, total, floor = _reais(earned_cents), Decimal(0), Decimal(0)
    for top, rate in table.inss:
        total += max(Decimal(0), min(earned, top) - floor) * rate
        floor = top
    return _cents(total)


def income_tax(earned_cents: int, deductions_cents: int, dependents: int, table: Table) -> int:
    """`deductions`: INSS e previdência privada."""
    earned = _reais(earned_cents)
    deducted = max(_reais(deductions_cents) + dependents * table.dependent, table.simplified)
    base = max(Decimal(0), earned - deducted)
    rate, less = next((r, x) for top, r, x in table.tax if top is None or base <= top)
    tax = max(Decimal(0), base * rate - less)
    if earned <= table.exempt:
        return 0
    if earned <= table.reduced:
        # A redução olha o rendimento inteiro, e não a base já com os descontos.
        start, slope = table.reduction
        tax = max(Decimal(0), tax - max(Decimal(0), start - slope * earned))
    return _cents(tax)


def divisor(weekly_hours: int) -> int:
    """Horas pagas por mês, já com o descanso: 44 por semana são 220; 40 são 200 (Súmula 431)."""
    return weekly_hours * 5


def expected_minutes(month: str, weekly_hours: int) -> int:
    """De segunda a sexta, sem os feriados nacionais."""
    days = sum(day.weekday() < 5 and holiday(day) is None for day in _days(month))
    return days * weekly_hours * 60 // 5


def _days(month: str) -> list[date]:
    year, number = int(month[:4]), int(month[5:])
    return [date(year, number, day) for day in range(1, monthrange(year, number)[1] + 1)]


@dataclass(frozen=True)
class Hours:
    """O efeito das horas no mês, em centavos."""

    extra_minutes: int
    extra: int
    special: int
    rest: int
    missing_minutes: int
    missing: int


def hours_effect(
    month: str,
    gross_cents: int,
    weekly_hours: int,
    extra_rate: int,
    expected: int,
    worked: int,
    special: int,
) -> Hours:
    """`special`: das horas feitas, as de domingo ou feriado, que se pagam em dobro."""
    minute = Decimal(gross_cents) / 100 / divisor(weekly_hours) / 60
    balance = worked - special - expected
    more, less = max(0, balance), max(0, -balance)
    extra = _cents(minute * more * (100 + extra_rate) / 100)
    doubled = _cents(minute * special * 2)
    # As extras também contam no descanso da semana: a média por dia útil (o sábado é um deles)
    # vale para cada domingo e feriado (Súmula 172).
    days = _days(month)
    resting = sum(day.weekday() == 6 or holiday(day) is not None for day in days)
    rest = _cents(_reais(extra + doubled) * resting / (len(days) - resting))
    missing = min(gross_cents, _cents(minute * less))
    return Hours(more, extra, doubled, rest, less, missing)
