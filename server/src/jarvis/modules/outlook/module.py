"""Módulo "previsao": quanto deve sobrar em cada mês e se uma compra cabe.

Não grava nada. As contas são simples e aparecem na resposta, para a pessoa conferir.
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from jarvis.core.command import Response
from jarvis.core.module import Context, Module, action
from jarvis.core.text import listed, plain
from jarvis.modules.cards.module import installments_ahead, loans_due
from jarvis.modules.cards.repository import CardsRepository
from jarvis.modules.finance.models import Kind, Transaction
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.finance.places import is_installment
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.outlook.models import MonthLeft, Outlook, OutlookArgs, Verdict
from jarvis.modules.planning.models import Bill
from jarvis.modules.planning.plan import (
    bills_in,
    complete_months,
    day_in,
    month_of,
    pays,
    shift,
)
from jarvis.modules.planning.repository import BillRow, PlanningRepository

SHOWN = 3  # meses mostrados quando ninguém pergunta de uma compra
AHEAD = 12  # até onde vale somar as sobras: mais longe que isso é chute
CLOSED = timedelta(days=7)  # uma fatura recém-fechada ainda está em dia
GAVE_UP = timedelta(days=75)  # depois disso, a pessoa parou de trazer faturas
TIGHT = 0.1  # sobrar menos que isso da renda é apertado


@dataclass(frozen=True)
class _Known:
    """O que os lançamentos dizem de um mês. Cada conta fica no mês dela, mesmo se foi paga nos
    últimos dias do anterior: senão um mês teria dois salários, e o outro, nenhum."""

    income: int
    fixed_income: int  # a parte que vem de receitas fixas
    bills: int
    spent: int  # gastos soltos, com as parcelas
    everyday: int  # gastos soltos, sem as parcelas nem o que é de uma conta fixa


def _is_refund(item: Transaction) -> bool:
    """Dinheiro que voltou não é renda: ele desfaz um gasto."""
    return item.kind is Kind.income and plain(item.description).startswith("estorno")


class _Reader:
    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx
        self._money = TransactionRepository(ctx.db)
        planning = PlanningRepository(ctx.db)
        self.rows = planning.bills()
        self._aliases, self._refusals = planning.aliases(), planning.refusals()
        self._bills: dict[str, list[Bill]] = {}

    def bills(self, month: str) -> list[Bill]:
        if month not in self._bills:
            self._bills[month] = bills_in(self._ctx, month)
        return self._bills[month]

    def _is_from(self, row: BillRow, item: Transaction) -> bool:
        return (
            row.kind is item.kind
            and (row.id, item.id) not in self._refusals
            and pays(row, item.description, item.amount_cents, self._aliases) is not None
        )

    def known(self, month: str) -> _Known:
        near = [b for i in (-1, 0, 1) for b in self.bills(shift(month, i))]
        paying = {b.transaction_id for b in near}
        # O mesmo valor com outro nome: enquanto a pessoa não confirma, conta uma vez só.
        paying |= {b.lookalike.id for b in near if b.lookalike}
        loose = [t for t in self._money.list_month(month) if t.id not in paying]
        spent = [t for t in loose if t.kind is Kind.expense]
        refunds = sum(t.amount_cents for t in loose if _is_refund(t))
        total = sum(t.amount_cents for t in spent)
        everyday = sum(
            t.amount_cents
            for t in spent
            if not is_installment(t.description) and not any(self._is_from(r, t) for r in self.rows)
        )

        def fixed(kind: Kind) -> int:
            return sum(
                b.amount_cents if b.paid_cents is None else b.paid_cents
                for b in self.bills(month)
                if b.kind is kind
            )

        other = sum(t.amount_cents for t in loose if t.kind is Kind.income and not _is_refund(t))
        return _Known(
            income=fixed(Kind.income) + other + max(0, refunds - total),
            fixed_income=fixed(Kind.income),
            bills=fixed(Kind.expense),
            spent=max(0, total - refunds),
            everyday=max(0, everyday - refunds),
        )

    def late(self, month: str) -> list[BillRow]:
        """Contas cadastradas depois do vencimento: começam a valer no mês que vem, mas neste o
        dinheiro também entrou ou saiu. Só as que não têm um lançamento parecido."""
        others = {b.transaction_id for i in (-1, 1) for b in self.bills(shift(month, i))}
        items = [t for t in self._money.list_month(month) if t.id not in others]
        return [
            row
            for row in self.rows
            if row.first_month == shift(month, 1)
            and not any(b.id == row.id for b in self.bills(month))
            and not any(
                t.kind is row.kind and (t.amount_cents == row.amount_cents or self._is_from(row, t))
                for t in items
            )
        ]


def _last_purchase(ctx: Context) -> date | None:
    """Até que dia as faturas contam os gastos. None: não usa faturas, ou elas estão em dia."""
    repo = CardsRepository(ctx.db)
    last: dict[str, date] = {}
    for statement in repo.statements():
        if plain(statement.card) not in last:
            last[plain(statement.card)] = max(i.date for i in repo.items(statement.id))
    waiting = [day for day in last.values() if CLOSED < ctx.today - day <= GAVE_UP]
    return min(waiting, default=None)


def _average(values: list[int]) -> int:
    return round(sum(values) / len(values)) if values else 0


def _split(price: int, parts: int) -> list[int]:
    """Os centavos que sobram da divisão vão na primeira parcela."""
    each = price // parts
    return [each + price % parts, *[each] * (parts - 1)]


def forecast(ctx: Context, args: OutlookArgs) -> Outlook:
    read, now = _Reader(ctx), month_of(ctx.today)
    learned = complete_months(ctx)
    behind = _last_purchase(ctx)
    if behind is not None:  # um mês sem a fatura dele parece barato
        learned = [m for m in learned if day_in(m, 31) <= behind + CLOSED] or learned
    complete = [read.known(m) for m in learned]
    current = read.known(now)
    usual = _average([k.everyday for k in complete])
    # Na primeira vez não há mês completo: vale o que já entrou neste.
    earned = _average([k.income for k in complete if k.income]) or current.income
    late = read.late(now)
    expected = sum(r.amount_cents for r in late if r.kind is Kind.income)
    # Uma compra de dezembro vai na fatura que vence em janeiro.
    ahead = {shift(m.month, -1): m.total_cents for m in installments_ahead(ctx)}
    for due, cents in loans_due(ctx).items():
        ahead[shift(due, -1)] = ahead.get(shift(due, -1), 0) + cents

    price = to_cents(args.price) if args.price is not None else None
    count = SHOWN if price is None else max(args.installments, AHEAD)
    fixed = any(row.kind is Kind.income for row in read.rows)
    days = monthrange(ctx.today.year, ctx.today.month)[1]
    to_go = days - ctx.today.day + 1
    rest = round(usual * to_go / days)
    months: list[MonthLeft] = []
    for i in range(count):
        month = shift(now, i)
        known = current if i == 0 else read.known(month)
        income = known.income if fixed else max(known.income, earned)
        bills, still = known.bills, usual
        if i == 0:
            income = max(income, known.fixed_income + expected)
            bills += sum(r.amount_cents for r in late if r.kind is Kind.expense)
            # Com a fatura por vir, o que falta aparecer pode já ter sido gasto.
            still = rest if behind is None else max(rest, usual - known.everyday)
        installments = ahead.get(month, 0)
        left = income - bills - known.spent - still - installments
        months.append(
            MonthLeft(
                month=month,
                income_cents=income,
                bills_cents=bills,
                spent_cents=known.spent,
                usual_cents=still,
                installments_cents=installments,
                left_cents=left,
                purchase_cents=0,
                after_cents=left,
            )
        )

    income_known = fixed or earned > 0
    daily = max(0, months[0].left_cents + rest) // to_go if income_known else None
    notes: list[str] = []
    if late:
        notes.append(
            f"Contei {listed([row.name for row in late])} também neste mês, mesmo sem o lançamento."
        )
    if behind is not None and usual:
        notes.append(
            f"As faturas contam até {behind:%d/%m}: daí em diante, usei o gasto de costume."
        )
    result = Outlook(
        months=months[:SHOWN],
        income_known=income_known,
        income_guessed=income_known and not fixed,
        usual_months=len(complete),
        notes=notes,
        daily_cents=daily,
        price_cents=price,
        installments=args.installments,
        verdict=None,
        saved_by=None,
        split_in=None,
        reserve_percent=None,
    )
    if price is None:
        return result
    parts = _split(price, args.installments)
    bought = [
        m.model_copy(update={"purchase_cents": part, "after_cents": m.left_cents - part})
        for m, part in zip(months, parts, strict=False)
    ]
    result.months = [*bought, *months[len(bought) : SHOWN]]
    result.verdict = _verdict(bought) if income_known else Verdict.unknown
    reserve = PlanningRepository(ctx.db).reserve()
    if reserve and reserve[1] > 0:
        result.reserve_percent = round(price * 100 / reserve[1])
    if result.verdict is Verdict.short:
        result.saved_by = _saved_by(months[:AHEAD], price)
        result.split_in = next(
            (n for n in range(args.installments + 1, AHEAD + 1) if _all_fit(months, price, n)),
            None,
        )
    return result


def _verdict(bought: list[MonthLeft]) -> Verdict:
    if any(m.after_cents < 0 for m in bought):
        return Verdict.short
    tight = any(m.after_cents < m.income_cents * TIGHT for m in bought)
    return Verdict.tight if tight else Verdict.fits


def _all_fit(months: list[MonthLeft], price: int, parts: int) -> bool:
    return all(m.left_cents >= part for m, part in zip(months, _split(price, parts), strict=False))


def _saved_by(months: list[MonthLeft], price: int) -> str | None:
    """Um mês que fecha no vermelho come a sobra dos outros."""
    saved = 0
    for month in months:
        saved += month.left_cents
        if saved >= price:
            return month.month
    return None


def _name(month: str) -> str:
    return f"{month[5:]}/{month[:4]}"


def _month_line(m: MonthLeft) -> str:
    parts = [f"entra {format_brl(m.income_cents)}", f"contas fixas {format_brl(m.bills_cents)}"]
    if m.spent_cents:
        parts.append(f"já gasto no dia a dia {format_brl(m.spent_cents)}")
    if m.usual_cents:
        parts.append(f"costuma gastar mais {format_brl(m.usual_cents)}")
    if m.installments_cents:
        parts.append(f"parcelas e dinheiro adiantado {format_brl(m.installments_cents)}")
    line = f"- {_name(m.month)}: sobra {format_brl(m.left_cents)} ({', '.join(parts)})"
    if m.purchase_cents:
        line += f"; com a compra ({format_brl(m.purchase_cents)}), {format_brl(m.after_cents)}"
    return line


def _answer(data: Outlook) -> str:
    price, parts = data.price_cents or 0, data.installments
    how = "à vista" if parts == 1 else f"em {parts}x de {format_brl(price // parts)}"
    what = f"{format_brl(price)} {how}"
    if data.verdict is Verdict.fits:
        return f"CABE: {what}."
    bought = [m for m in data.months if m.purchase_cents]
    worst = min(bought, key=lambda m: m.after_cents)
    if data.verdict is Verdict.tight:
        return (
            f"CABE, MAS APERTA: {what}. Em {_name(worst.month)} sobrariam só"
            f" {format_brl(worst.after_cents)}."
        )
    text = f"NÃO CABE: {what}. Em {_name(worst.month)} faltariam {format_brl(-worst.after_cents)}."
    if data.saved_by:
        text += f" Juntando o que sobra, dá para pagar à vista em {_name(data.saved_by)}."
    if data.split_in:
        text += f" Sem juros, caberia em {data.split_in}x."
    return text


def outlook_text(data: Outlook) -> str:
    if not data.income_known:
        return (
            "Não dá para prever: falta saber quanto entra por mês. Cadastre o salário como receita"
            " fixa em Finanças (nome, valor e dia)."
        )
    lines = [_answer(data)] if data.verdict else []
    lines.append("PREVISÃO por mês:")
    lines += [_month_line(m) for m in data.months]
    if data.daily_cents is not None:
        lines.append(
            f"Até o fim deste mês, dá para gastar até {format_brl(data.daily_cents)} por dia no"
            " total, sem faltar."
        )
    if data.income_guessed:
        lines.append("Não há receita fixa cadastrada: usei o que costuma entrar.")
    if not data.usual_months:
        lines.append("Ainda não há um mês completo de gastos: o dia a dia ficou de fora da conta.")
    lines += data.notes
    if data.reserve_percent is not None:
        lines.append(f"A compra equivale a {data.reserve_percent}% da reserva.")
    return "\n".join(lines)


def _limits(ctx: Context) -> str:
    """Caber no mês não é caber no limite da categoria: a conversa precisa dos dois."""
    money = TransactionRepository(ctx.db).expenses_by_category(month_of(ctx.today))
    spent = {c.category: c.total_cents for c in money}
    left = {c: v - spent.get(c, 0) for c, v in PlanningRepository(ctx.db).budgets().items()}
    if not left:
        return ""
    said = (
        f"{c}, restam {format_brl(v)}" if v >= 0 else f"{c}, passou {format_brl(-v)}"
        for c, v in left.items()
    )
    return f"\nLimites por categoria neste mês: {'; '.join(said)}."


class OutlookModule(Module):
    name = "previsao"

    @action(
        "sobra",
        "PREVÊ quanto vai sobrar no mês e se uma compra que a pessoa AINDA NÃO FEZ cabe, à vista ou"
        " parcelada. Para “posso comprar um celular de 2 mil em 10x?”, “dá pra gastar 300 hoje?” e"
        " “quanto posso gastar até o fim do mês?”. Não registra nada. Quanto resta numa CATEGORIA,"
        " como mercado, está em planejamento_panorama",
        args=OutlookArgs,
        result=Outlook,
        text_arg="price",
        needs_ok=False,
        reads=True,
    )
    def sobra(self, ctx: Context, args: OutlookArgs) -> Response[Outlook]:
        data = forecast(ctx, args)
        return Response.success(outlook_text(data) + _limits(ctx), data)
