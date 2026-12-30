"""Módulo "investimentos": quanto há, quanto rendeu de verdade e quanto deve render.

A estimativa anda sozinha pelo CDI; o saldo que a pessoa informa sempre vale mais que ela.
"""

import logging
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from jarvis.core.command import Arguments, Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.core.text import plain
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.investments import cdi, migrations
from jarvis.modules.investments.fund import (
    Cdi,
    Result,
    annual_growth,
    automatic,
    project,
    simulate,
)
from jarvis.modules.investments.models import (
    CdiArgs,
    CorrectMoveArgs,
    EditInvestmentArgs,
    Investment,
    InvestmentIdArgs,
    InvestmentKind,
    InvestmentMoveArgs,
    InvestmentPlanArgs,
    InvestmentUpdateArgs,
    MonthlyArgs,
    Move,
    MoveKind,
    NewInvestmentArgs,
    NoArgs,
    Plan,
    Portfolio,
    RemoveMoveArgs,
    YieldItem,
    YieldMonth,
    YieldReport,
)
from jarvis.modules.investments.repository import InvestmentRepository, InvestmentRow
from jarvis.modules.investments.yields import report
from jarvis.modules.planning.plan import day_in, month_of, shift

log = logging.getLogger(__name__)

SHOWN_MOVES = 12
RETRY = timedelta(hours=1)
# O Banco Central entrega no máximo 10 anos por pedido.
OLDEST = timedelta(days=3600)
# O IPCA de um mês sai perto do dia 10 do seguinte.
INFLATION_AGE = timedelta(days=70)
INFLATION_RETRY = timedelta(hours=12)
SHOWN_MONTHS = 6


def percent(rate: int) -> str:
    """11000 → "110%"; 1365 → "13,65%"."""
    return f"{rate / 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _rate(value: Decimal | None) -> int | None:
    return None if value is None else round(value * 100)


def terms(kind: InvestmentKind, rate: int | None) -> str:
    if rate is None:
        return "previdência" if kind is InvestmentKind.pension else "sem taxa combinada"
    unit = "ao ano" if kind is InvestmentKind.fixed else "do CDI"
    return f"{percent(rate)} {unit}"


def _line(item: Investment) -> str:
    text = f"{item.name} ({terms(item.kind, item.rate)}): {format_brl(item.value_cents)}"
    if item.estimated:
        text += " ESTIMADO"
    if item.confirmed_date and item.confirmed_cents is not None:
        text += f", saldo real de {item.confirmed_date:%d/%m}: {format_brl(item.confirmed_cents)}"
    text += f"; rendeu {format_brl(item.earned_cents)} até hoje"
    if item.company_cents:
        text += f"; a empresa pôs {format_brl(item.company_cents)}"
    if item.net_cents is not None:
        text += f"; tirando o imposto, cerca de {format_brl(item.net_cents)}"
    if item.real_rate is not None:
        text += f"; na prática, {percent(item.real_rate)} do CDI"
    if item.plan and item.plan.own_cents + item.plan.company_cents:
        text += f"; aporte automático de {format_brl(item.plan.own_cents)} por mês"
        if item.plan.company_cents:
            text += f" mais {format_brl(item.plan.company_cents)} da empresa"
    return text


def portfolio_text(data: Portfolio) -> str:
    if not data.investments:
        return "Nenhum investimento cadastrado. Cadastre em Dinheiro → Investimentos."
    lines = [
        f"Total investido hoje: {format_brl(data.total_cents)}"
        f" ({format_brl(data.pension_cents)} em previdência)."
        f" Rendimento até hoje: {format_brl(data.earned_cents)}."
    ]
    for item in data.investments:
        growth = annual_growth(item.kind, item.rate, item.real_rate, data.cdi)
        # Pronta, para a IA não multiplicar 110% por 13,65% de cabeça: juros compostos dão mais.
        yearly = f"; rende {percent(round(growth * 10_000))} ao ano hoje" if growth else ""
        lines.append(f"- {_line(item)}{yearly}")
    if data.cdi is None:
        lines.append("Falta a taxa do CDI para estimar o rendimento.")
    else:
        lines.append(f"CDI: {percent(data.cdi)} ao ano.")
    ahead = ", ".join(
        f"{p.years} ano{'s' if p.years > 1 else ''} {format_brl(p.total_cents)}"
        for p in data.projections
    )
    lines.append(f"PROJEÇÃO com a taxa e os aportes de hoje, sem imposto: {ahead}.")
    return "\n".join(lines)


def _yield_line(item: YieldItem) -> str:
    if item.yearly is None:
        return f"{item.name}: falta a taxa, ou dois saldos reais, para analisar os juros"
    text = f"{item.name}: rende {percent(item.yearly)} ao ano"
    if item.month_cents is not None:
        text += f", cerca de {format_brl(item.month_cents)} por mês"
    if item.yearly_net is not None and item.taxed:
        text += f"; {percent(item.yearly_net)} já sem o imposto de quem espera 2 anos"
    if item.above_inflation is not None:
        side = "acima" if item.above_inflation >= 0 else "abaixo"
        text += f"; {percent(abs(item.above_inflation))} ao ano {side} da inflação"
    if item.year_gap_cents:
        side = "a mais" if item.year_gap_cents > 0 else "a menos"
        text += f"; {format_brl(abs(item.year_gap_cents))} {side} por ano que 100% do CDI"
    return text


def yield_text(data: YieldReport) -> str:
    if not data.items:
        return "Nenhum investimento cadastrado. Cadastre em Dinheiro → Investimentos."
    lines = [f"Juros, ESTIMATIVA na taxa de hoje: {format_brl(data.month_cents)} por mês."]
    lines += [f"- {_yield_line(item)}" for item in data.items]
    past = [f"{m.month[5:]}/{m.month[:4]} {format_brl(m.earned_cents)}" for m in data.months]
    if past:
        lines.append(f"Rendeu em cada mês (o último ainda não acabou): {', '.join(past)}.")
    if data.cdi is not None:
        lines.append(f"CDI: {percent(data.cdi)} ao ano.")
    if data.inflation is not None:
        lines.append(f"Inflação (IPCA) em 12 meses: {percent(data.inflation)}.")
    return "\n".join(lines)


def _result(ctx: Context, row: InvestmentRow, until: date) -> tuple[Result, list[Move]]:
    repo = InvestmentRepository(ctx.db)
    moves = [
        *repo.moves().get(row.id, []),
        *automatic(repo.plans().get(row.id, []), until),
    ]
    return simulate(row.kind, row.rate, moves, Cdi(repo.rates()), until), moves


@dataclass(frozen=True)
class Total:
    cents: int | None
    estimated: bool


def _spans(
    ctx: Context, first: date, last: date, investment_id: int | None = None
) -> Iterator[tuple[Result, Result]]:
    """(antes, depois) de cada investimento no período. O que foi cadastrado dentro dele conta a
    partir do dia do cadastro: o saldo que ele já tinha não foi posto agora."""
    for row in InvestmentRepository(ctx.db).all():
        if investment_id is not None and row.id != investment_id:
            continue
        moves = _result(ctx, row, last)[1]
        if not moves:
            continue
        # O dia do primeiro saldo é o do cadastro; um aporte pode ser lançado com data de antes.
        balances = [move.date for move in moves if move.kind is MoveKind.balance]
        opened = min(balances or [move.date for move in moves])
        if opened > last:
            continue
        before = _result(ctx, row, max(opened, first - timedelta(days=1)))[0]
        yield before, _result(ctx, row, last)[0]


def moved_between(ctx: Context, first: date, last: date) -> tuple[int, int, int]:
    """(do bolso, da empresa, rendeu) no período."""
    own = company = earned = 0
    for before, after in _spans(ctx, first, last):
        own += after.own - before.own
        company += after.company - before.company
        earned += after.earned - before.earned
    return own, company, earned


def grown_between(ctx: Context, first: date, last: date, investment_id: int | None) -> int:
    """Quanto o valor mudou no período, com aportes, rendimento e retiradas. None = todos."""
    spans = _spans(ctx, first, last, investment_id)
    return sum(round(after.value) - round(before.value) for before, after in spans)


def values_on(ctx: Context, days: Sequence[date], investment_id: int | None = None) -> list[Total]:
    """Quanto havia em cada dia. Antes do primeiro movimento, não há valor."""
    repo = InvestmentRepository(ctx.db)
    known, plans, cdi_rates = repo.moves(), repo.plans(), Cdi(repo.rates())
    rows = [row for row in repo.all() if investment_id in (None, row.id)]
    found: list[Total] = []
    for day in days:
        cents, started, estimated = 0, False, False
        for row in rows:
            moves = [*known.get(row.id, []), *automatic(plans.get(row.id, []), day)]
            if not any(move.date <= day for move in moves):
                continue
            result = simulate(row.kind, row.rate, moves, cdi_rates, day)
            started = True
            cents += round(result.value)
            estimated |= round(result.value) != round(result.flat)
        found.append(Total(cents if started else None, estimated))
    return found


def first_day(ctx: Context, investment_id: int | None) -> date | None:
    """O dia do movimento mais antigo."""
    moves = InvestmentRepository(ctx.db).moves()
    days = [
        move.date
        for owner, found in moves.items()
        if investment_id in (None, owner)
        for move in found
    ]
    return min(days, default=None)


_MOVE_NAMES = {
    MoveKind.own: "Aporte",
    MoveKind.company: "Aporte da empresa",
    MoveKind.withdraw: "Retirada",
}


class InvestmentsModule(Module):
    name = "investimentos"

    def __init__(
        self,
        fetch: cdi.Fetch = cdi.fetch,
        fetch_inflation: cdi.FetchInflation = cdi.fetch_inflation,
    ) -> None:
        self._fetch = fetch
        self._fetch_inflation = fetch_inflation
        self._last_try: datetime | None = None
        self._last_inflation: datetime | None = None

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    # --- CDI ---

    def sync(self, ctx: Context) -> None:
        """Busca o que falta do CDI e da inflação, e só se houver investimento."""
        repo = InvestmentRepository(ctx.db)
        if repo.all():
            self._sync_cdi(ctx, repo)
            self._sync_inflation(ctx, repo)

    def _sync_inflation(self, ctx: Context, repo: InvestmentRepository) -> None:
        known = repo.inflation()
        if known is not None and ctx.today - known[0] < INFLATION_AGE:
            return
        if self._last_inflation is not None and ctx.now - self._last_inflation < INFLATION_RETRY:
            return
        self._last_inflation = ctx.now
        try:
            found = self._fetch_inflation()
        except JarvisError as exc:
            log.warning("Inflação: %s", exc.message)
            return
        if found is not None:
            repo.put_inflation(*found)

    def _sync_cdi(self, ctx: Context, repo: InvestmentRepository) -> None:
        """Sem rede, tenta depois."""
        yesterday = ctx.today - timedelta(days=1)
        while not cdi.is_business_day(yesterday):
            yesterday -= timedelta(days=1)
        rates = repo.rates()
        dates = [m.date for moves in repo.moves().values() for m in moves]
        first = max(min(dates, default=yesterday), ctx.today - OLDEST)
        first = min(first, yesterday)  # ao menos a taxa mais recente
        # Uma semana de folga: o primeiro dia pode cair num feriado prolongado.
        if rates and min(rates) <= first + timedelta(days=7):
            if max(rates) >= yesterday:
                return
            first = max(rates) + timedelta(days=1)
        if self._last_try is not None and ctx.now - self._last_try < RETRY:
            return
        self._last_try = ctx.now
        try:
            found = self._fetch(first, ctx.today)
        except JarvisError as exc:
            log.warning("CDI: %s", exc.message)
            return
        with ctx.db.transaction():
            repo.put_rates(found)

    # --- Consulta ---

    @staticmethod
    def _find(ctx: Context, wanted: str) -> InvestmentRow:
        """Pelo número ou pelo nome, sem acento; um pedaço serve se só um tiver."""
        rows = InvestmentRepository(ctx.db).all()
        text = plain(wanted.strip().removeprefix("#"))
        found = [r for r in rows if text.isdigit() and r.id == int(text)]
        found = found or [r for r in rows if plain(r.name) == text]
        found = found or [r for r in rows if text in plain(r.name) or plain(r.name) in text]
        if len(found) == 1:
            return found[0]
        names = ", ".join(r.name for r in found or rows) or "nenhum"
        problem = (
            "Mais de um investimento parecido" if found else f"Investimento “{wanted}” não achado"
        )
        raise JarvisError(f"{problem}. Cadastrados: {names}.")

    def _investment(self, ctx: Context, row: InvestmentRow, now: Cdi) -> Investment:
        result, moves = _result(ctx, row, ctx.today)
        plans = InvestmentRepository(ctx.db).plans().get(row.id, [])
        value = round(result.value)
        rent = row.kind in (InvestmentKind.cdi, InvestmentKind.fixed)
        current = now.last[1] if now.last else None
        growth = annual_growth(row.kind, row.rate, result.real_rate, current)
        return Investment(
            id=row.id,
            name=row.name,
            kind=row.kind,
            rate=row.rate,
            taxed=row.taxed,
            note=row.note,
            plan=plans[-1] if plans else None,
            value_cents=value,
            estimated=value != round(result.flat),
            has_estimate=growth != 0,
            confirmed_cents=result.confirmed[1] if result.confirmed else None,
            confirmed_date=result.confirmed[0] if result.confirmed else None,
            own_cents=result.own,
            company_cents=result.company,
            withdrawn_cents=result.withdrawn,
            earned_cents=result.earned,
            net_cents=round(result.value - result.tax) if rent and row.taxed else None,
            real_rate=result.real_rate,
            moves=sorted(moves, key=lambda m: (m.date, m.id or 0), reverse=True)[:SHOWN_MOVES],
        )

    def portfolio(self, ctx: Context) -> Portfolio:
        repo = InvestmentRepository(ctx.db)
        rates = Cdi(repo.rates())
        items = [self._investment(ctx, row, rates) for row in repo.all()]
        current = rates.last[1] if rates.last else None
        plans = [i.plan for i in items if i.plan is not None]
        return Portfolio(
            investments=items,
            total_cents=sum(i.value_cents for i in items),
            pension_cents=sum(i.value_cents for i in items if i.kind is InvestmentKind.pension),
            own_cents=sum(i.own_cents for i in items),
            company_cents=sum(i.company_cents for i in items),
            withdrawn_cents=sum(i.withdrawn_cents for i in items),
            earned_cents=sum(i.earned_cents for i in items),
            monthly_own_cents=sum(p.own_cents for p in plans),
            monthly_company_cents=sum(p.company_cents for p in plans),
            cdi=current,
            cdi_date=rates.last[0] if rates.last else None,
            projections=project(
                [
                    (
                        i.value_cents,
                        annual_growth(i.kind, i.rate, i.real_rate, current),
                        i.plan.own_cents + i.plan.company_cents if i.plan else 0,
                    )
                    for i in items
                ]
            ),
        )

    def _done(self, ctx: Context, message: str) -> Response[Portfolio]:
        return Response.success(message, self.portfolio(ctx))

    def ai_context(self, ctx: Context) -> str | None:
        # Só os nomes: com os valores aqui, a IA os confundia com o que a pessoa tem guardado.
        names = ", ".join(row.name for row in InvestmentRepository(ctx.db).all())
        return f"Investimentos: {names}" if names else None

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        repo = InvestmentRepository(ctx.db)
        if isinstance(args, NewInvestmentArgs):
            known = {row.id for row in repo.all()}

            def remove(_: Portfolio) -> Command | None:
                new = [row.id for row in repo.all() if row.id not in known]
                if len(new) != 1:
                    return None
                return Command(module=self.name, action="remover", args={"id": new[0]})

            return remove
        if not isinstance(args, InvestmentMoveArgs | InvestmentUpdateArgs):
            return None
        row = self._find(ctx, args.investment)
        before = {move.id for move in repo.moves().get(row.id, [])}

        def remove_move(_: Portfolio) -> Command | None:
            after = {move.id for move in repo.moves().get(row.id, [])}
            # Um saldo novo no mesmo dia tomou o lugar do outro: não há como voltar.
            if len(after - before) != 1 or before - after:
                return None
            sent: Arguments = {"id": (after - before).pop()}
            return Command(module=self.name, action="remover_movimento", args=sent)

        return remove_move

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        repo = InvestmentRepository(ctx.db)
        wanted, moves = int(str(undo.args["id"])), repo.moves()
        if undo.action == "remover":
            row = next((row for row in repo.all() if row.id == wanted), None)
            if row is None:
                return None
            return {**asdict(row), "moves": [m.model_dump(mode="json") for m in moves[row.id]]}
        move = next((m for group in moves.values() for m in group if m.id == wanted), None)
        return move.model_dump(mode="json") if move else None

    def _last_move(self, ctx: Context, args: CorrectMoveArgs) -> tuple[InvestmentRow, Move]:
        row = self._find(ctx, args.investment)
        moves = InvestmentRepository(ctx.db).moves().get(row.id, [])
        real = [m for m in moves if m.id and m.kind is not MoveKind.balance]
        if args.move:  # o que estava no cartão, mesmo que outro tenha entrado depois
            real = [m for m in real if m.id == args.move]
        if not real:
            raise JarvisError(f"{row.name} não tem aporte nem retirada para corrigir.")
        return row, max(real, key=lambda m: m.id or 0)

    def pin(self, ctx: Context, args: Any, sent: dict[str, Any]) -> dict[str, Any]:
        if isinstance(args, CorrectMoveArgs):
            row, move = self._last_move(ctx, args)
            return {**sent, "investment": str(row.id), "move": move.id}
        return sent

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, CorrectMoveArgs):
            row, move = self._last_move(ctx, args)
            what, value = _MOVE_NAMES[move.kind], format_brl(move.amount_cents)
            return f"{row.name}: {what} de {value} em {move.date:%d/%m}"
        if isinstance(args, InvestmentMoveArgs | InvestmentUpdateArgs | MonthlyArgs):
            row = self._find(ctx, args.investment)
            rates = Cdi(InvestmentRepository(ctx.db).rates())
            return _line(self._investment(ctx, row, rates))
        return None

    @action(
        "resumo",
        "Investimentos: valor de cada um, rendimento, previdência, CDI de hoje e projeção",
        args=NoArgs,
        result=Portfolio,
        needs_ok=False,
        reads=True,
    )
    def resumo(self, ctx: Context, args: NoArgs) -> Response[Portfolio]:
        data = self.portfolio(ctx)
        return Response.success(portfolio_text(data), data)

    @staticmethod
    def _months(ctx: Context) -> list[YieldMonth]:
        """Desde o mês do primeiro cadastro, no máximo os últimos `SHOWN_MONTHS`."""
        repo = InvestmentRepository(ctx.db)
        balances = [
            m.date for moves in repo.moves().values() for m in moves if m.kind is MoveKind.balance
        ]
        if not balances:
            return []
        now = month_of(ctx.today)
        month = max(month_of(min(balances)), shift(now, 1 - SHOWN_MONTHS))
        found: list[YieldMonth] = []
        while month <= now:
            first, last = day_in(month, 1), min(day_in(month, 31), ctx.today)
            earned = moved_between(ctx, first, last)[2]
            found.append(YieldMonth(month=month, earned_cents=earned))
            month = shift(month, 1)
        return found

    @action(
        "juros",
        "Análise do rendimento dos INVESTIMENTOS: quanto renderam em cada mês, quanto rendem por"
        " mês hoje, e se ganham do CDI e da inflação",
        args=NoArgs,
        result=YieldReport,
        needs_ok=False,
        reads=True,
    )
    def juros(self, ctx: Context, args: NoArgs) -> Response[YieldReport]:
        repo = InvestmentRepository(ctx.db)
        items = self.portfolio(ctx).investments
        data = report(items, self._months(ctx), Cdi(repo.rates()), repo.inflation())
        return Response.success(yield_text(data), data)

    # --- Mudanças ---

    @staticmethod
    def _refuse_repeated(repo: InvestmentRepository, name: str, but: int | None) -> None:
        if any(plain(r.name) == plain(name) and r.id != but for r in repo.all()):
            raise JarvisError(f"Já existe um investimento chamado {name}.")

    @staticmethod
    def _day(ctx: Context, day: date | None) -> date:
        if day is not None and day > ctx.today:
            raise JarvisError("Esse dia ainda não chegou.")
        return day or ctx.today

    @action(
        "novo",
        "Cadastra um investimento que a pessoa JÁ TEM ou acabou de abrir, com o saldo de hoje",
        args=NewInvestmentArgs,
        result=Portfolio,
        needs_ok=False,
    )
    def novo(self, ctx: Context, args: NewInvestmentArgs) -> Response[Portfolio]:
        repo = InvestmentRepository(ctx.db)
        balance = to_cents(args.balance)
        invested = to_cents(args.invested) if args.invested is not None else balance
        row = InvestmentRow(0, args.name, args.kind, _rate(args.rate), args.taxed, args.note)
        with ctx.db.transaction():
            self._refuse_repeated(repo, args.name, None)
            new = repo.add(row, ctx.now)
            if invested:
                repo.add_move(new, ctx.today, MoveKind.own, invested)
            repo.add_move(new, ctx.today, MoveKind.balance, balance)
        return self._done(ctx, f"{args.name}: {format_brl(balance)}, {terms(row.kind, row.rate)}.")

    @action(
        "movimentar",
        "Registra dinheiro que a pessoa COLOCOU (own) ou RETIROU (withdraw) de um investimento",
        args=InvestmentMoveArgs,
        result=Portfolio,
        needs_ok=False,
    )
    def movimentar(self, ctx: Context, args: InvestmentMoveArgs) -> Response[Portfolio]:
        day = self._day(ctx, args.date)
        cents = to_cents(args.amount)
        with ctx.db.transaction():
            row = self._find(ctx, args.investment)
            if args.kind is MoveKind.withdraw:
                has = round(_result(ctx, row, day)[0].value)
                if cents > has:
                    raise JarvisError(
                        f"{row.name} tem {format_brl(has)} em {day:%d/%m}, menos que"
                        f" {format_brl(cents)}. Se o saldo real é outro, atualize ele antes."
                    )
            InvestmentRepository(ctx.db).add_move(row.id, day, args.kind, cents)
        return self._done(
            ctx, f"{_MOVE_NAMES[args.kind]} de {format_brl(cents)} em {row.name}, {day:%d/%m}."
        )

    @action(
        "corrigir_movimento",
        "Troca o valor do último aporte ou retirada, quando a pessoa corrige o que disse: “na"
        " verdade foi 300”",
        args=CorrectMoveArgs,
        result=Portfolio,
    )
    def corrigir_movimento(self, ctx: Context, args: CorrectMoveArgs) -> Response[Portfolio]:
        with ctx.db.transaction():  # sai o errado e entra o certo, com as mesmas conferências
            row, move = self._last_move(ctx, args)
            InvestmentRepository(ctx.db).remove_move(move.id or 0)
            return self.movimentar(
                ctx,
                InvestmentMoveArgs(
                    investment=str(row.id), amount=args.amount, kind=move.kind, date=move.date
                ),
            )

    @action(
        "atualizar",
        "Grava o número REAL de um investimento: o saldo que aparece no banco (balance) ou quanto"
        " rendeu desde o último saldo (earned)",
        args=InvestmentUpdateArgs,
        result=Portfolio,
        needs_ok=False,
    )
    def atualizar(self, ctx: Context, args: InvestmentUpdateArgs) -> Response[Portfolio]:
        day = self._day(ctx, args.date)
        with ctx.db.transaction():
            row = self._find(ctx, args.investment)
            before = _result(ctx, row, day)[0]
            if args.balance is not None:
                balance = to_cents(args.balance)
            else:
                assert args.earned is not None
                balance = round(before.flat) + to_cents(args.earned)
            InvestmentRepository(ctx.db).add_move(row.id, day, MoveKind.balance, balance)
        text = f"{row.name}: {format_brl(balance)} em {day:%d/%m}."
        guess = round(before.value)
        if before.confirmed is not None and before.confirmed[0] < day:
            gain = balance - round(before.flat)
            verb = "Rendeu" if gain >= 0 else "Caiu"
            text += f" {verb} {format_brl(abs(gain))} desde {before.confirmed[0]:%d/%m}"
            if guess != round(before.flat):
                text += f"; a estimativa era {format_brl(guess - round(before.flat))}"
            text += "."
        return self._done(ctx, text)

    @action(
        "editar",
        "Corrige nome, tipo, taxa ou observação de um investimento",
        args=EditInvestmentArgs,
        result=Portfolio,
        for_ai=False,
    )
    def editar(self, ctx: Context, args: EditInvestmentArgs) -> Response[Portfolio]:
        repo = InvestmentRepository(ctx.db)
        with ctx.db.transaction():
            row = self._find(ctx, str(args.id))
            self._refuse_repeated(repo, args.name, row.id)
            repo.replace(
                InvestmentRow(row.id, args.name, args.kind, _rate(args.rate), args.taxed, args.note)
            )
        return self._done(ctx, f"Investimento corrigido: {args.name}.")

    @action(
        "aporte_automatico",
        "Define o aporte de todo mês, da pessoa e da empresa. Vale de amanhã em diante",
        args=InvestmentPlanArgs,
        result=Portfolio,
        for_ai=False,
    )
    def aporte_automatico(self, ctx: Context, args: InvestmentPlanArgs) -> Response[Portfolio]:
        own, company = to_cents(args.own), to_cents(args.company)
        # De amanhã em diante: o saldo informado hoje já tem o que entrou hoje.
        start = ctx.today + timedelta(days=1)
        with ctx.db.transaction():
            row = self._find(ctx, str(args.id))
            InvestmentRepository(ctx.db).set_plan(
                row.id, Plan(from_date=start, own_cents=own, company_cents=company, day=args.day)
            )
        if own + company == 0:
            return self._done(ctx, f"{row.name}: sem aporte automático.")
        extra = f" mais {format_brl(company)} da empresa" if company else ""
        return self._done(
            ctx, f"{row.name}: {format_brl(own)}{extra}, todo dia {args.day}, a partir de amanhã."
        )

    @action(
        "aporte_mensal",
        "Define quanto entra TODO mês num investimento, da pessoa e da empresa: “ponho 300 por mês"
        " na previdência e a empresa mais 300, dia 5”",
        args=MonthlyArgs,
        result=Portfolio,
    )
    def aporte_mensal(self, ctx: Context, args: MonthlyArgs) -> Response[Portfolio]:
        row = self._find(ctx, args.investment)
        company = args.company
        if company is None:  # quem só falou do próprio aporte não zerou o da empresa
            plans = InvestmentRepository(ctx.db).plans().get(row.id)
            company = Decimal(plans[-1].company_cents if plans else 0) / 100
        return self.aporte_automatico(
            ctx, InvestmentPlanArgs(id=row.id, own=args.own, company=company, day=args.day)
        )

    @action(
        "remover_movimento",
        "Apaga um movimento lançado errado",
        args=RemoveMoveArgs,
        result=Portfolio,
        text_arg="id",
        for_ai=False,
    )
    def remover_movimento(self, ctx: Context, args: RemoveMoveArgs) -> Response[Portfolio]:
        if not InvestmentRepository(ctx.db).remove_move(args.id):
            raise JarvisError(f"Movimento #{args.id} não encontrado.")
        return self._done(ctx, "Movimento apagado.")

    @action(
        "remover",
        "Apaga um investimento e todo o histórico dele",
        args=InvestmentIdArgs,
        result=Portfolio,
        text_arg="id",
        for_ai=False,
    )
    def remover(self, ctx: Context, args: InvestmentIdArgs) -> Response[Portfolio]:
        row = self._find(ctx, str(args.id))
        InvestmentRepository(ctx.db).remove(row.id)
        return self._done(ctx, f"Investimento apagado: {row.name}.")

    @action(
        "definir_cdi",
        "Informa o CDI de hoje à mão, para quando o Banco Central não responde",
        args=CdiArgs,
        result=Portfolio,
        text_arg="rate",
        for_ai=False,
    )
    def definir_cdi(self, ctx: Context, args: CdiArgs) -> Response[Portfolio]:
        rate = _rate(args.rate)
        assert rate is not None
        InvestmentRepository(ctx.db).put_rates({ctx.today: rate})
        return self._done(ctx, f"CDI: {percent(rate)} ao ano.")
