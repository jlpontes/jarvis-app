"""Módulo "planejamento": orçamentos, contas fixas e a meta de liberdade."""

import re
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from typing import Any

from jarvis.core.command import Arguments, Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.core.text import plain
from jarvis.modules.finance.models import DEFAULT_CATEGORY, STARTER_CATEGORIES, Kind
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.finance.places import guess_category, place_key
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.planning import migrations
from jarvis.modules.planning.models import (
    Bill,
    BillArgs,
    BillMonthArgs,
    BudgetArgs,
    ChangeBillArgs,
    EditBillArgs,
    Freedom,
    FreedomArgs,
    LinkBillArgs,
    NewBillArgs,
    NoArgs,
    Overview,
    OverviewArgs,
    PayBillArgs,
    ReserveDayArgs,
)
from jarvis.modules.planning.plan import (
    EARLY,
    bills_in,
    day_in,
    freedom,
    month_of,
    month_paid,
    open_bills,
    overview,
    shift,
)
from jarvis.modules.planning.repository import BillRow, PlanningRepository

INSTALLMENT = re.compile(r"parcela\s*\d|\b\d{1,2}\s*(/|de)\s*\d{1,2}\b", re.IGNORECASE)


def _find(ctx: Context, wanted: str) -> BillRow:
    """Pelo número ou pelo nome, sem acento; um pedaço do nome serve se só uma conta tiver."""
    bills = PlanningRepository(ctx.db).bills()
    text = plain(wanted.strip().removeprefix("#"))
    if text.isdigit():
        found = [b for b in bills if b.id == int(text)]
    else:
        found = [b for b in bills if plain(b.name) == text]
        found = found or [b for b in bills if text in plain(b.name) or plain(b.name) in text]
    if len(found) == 1:
        return found[0]
    names = ", ".join(b.name for b in found or bills) or "nenhuma"
    problem = "Mais de uma conta parecida" if found else f"Conta “{wanted}” não encontrada"
    raise JarvisError(f"{problem}. Contas fixas: {names}.")


def bill_line(bill: Bill) -> str:
    amount = format_brl(bill.paid_cents or bill.amount_cents)
    income = bill.kind is Kind.income
    if bill.paid_cents is not None:
        state = "recebida" if income else "paga"
    elif bill.on_card:
        state = f"vem no cartão perto do dia {bill.day}"
    else:
        state = f"{'entra' if income else 'vence'} dia {bill.due_date:%d/%m}, em aberto"
    return f"{bill.name}: {amount}, {state}"


def freedom_text(data: Freedom) -> str:
    if data.reserve_cents is None or data.cost_cents is None:
        missing = (
            "quanto você tem guardado" if data.reserve_cents is None else "quanto custa um mês"
        )
        return f"Meta de liberdade: falta saber {missing}."
    source = "informado" if data.cost_informed else f"média de {data.cost_months} mês(es)"
    text = (
        f"Liberdade: {format_brl(data.reserve_cents)} guardados pagam {_decimal(data.months)}"
        f" meses de vida ({format_brl(data.cost_cents)} por mês, {source})."
    )
    if data.goal_months:
        text += f" Meta: {data.goal_months} meses."
    if data.months_to_goal:
        text += f" Projeção: chega em cerca de {data.months_to_goal} meses, no ritmo atual."
    return text


def _decimal(value: float | None) -> str:
    return f"{value or 0:.1f}".replace(".", ",")


def overview_text(data: Overview) -> str:
    lines = [
        f"{data.month}: {format_brl(data.expense_cents)} em gastos"
        f" (mês anterior até o mesmo dia: {format_brl(data.before_cents)})."
    ]
    if data.budgets:
        lines.append("Orçamentos:")
        for b in data.budgets:
            spent, limit = format_brl(b.spent_cents), format_brl(b.limit_cents)
            left = b.limit_cents - b.spent_cents
            rest = f"restam {format_brl(left)}" if left >= 0 else f"passou {format_brl(-left)}"
            lines.append(f"- {b.category}: {spent} de {limit}, {rest}")
    if data.bills:
        lines.append("Contas fixas:")
        lines += [f"- {bill_line(b)}" for b in data.bills]
        lines.append(f"Previsto, ainda a pagar: {format_brl(data.open_expense_cents)}.")
    saved = [f"{m.month} {m.saved_percent}%" for m in data.months if m.saved_percent is not None]
    if saved:
        lines.append(f"Parte da renda guardada: {', '.join(saved)}.")
    lines.append(freedom_text(data.freedom))
    return "\n".join(lines)


class PlanningModule(Module):
    name = "planejamento"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def ai_context(self, ctx: Context) -> str | None:
        bills = [b for b in bills_in(ctx, month_of(ctx.today)) if b.paid_cents is None]
        waiting = {b.name: b for b in [*open_bills(ctx), *bills]}
        if not waiting:
            return None
        listed = ", ".join(f"{b.name} ({format_brl(b.amount_cents)})" for b in waiting.values())
        return f"Contas fixas em aberto: {listed}"

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if isinstance(args, NewBillArgs):
            before = {bill.id for bill in PlanningRepository(ctx.db).bills()}

            def close(_: Overview) -> Command | None:
                new = [b.id for b in PlanningRepository(ctx.db).bills() if b.id not in before]
                if len(new) != 1:
                    return None
                sent: Arguments = {"bill": str(new[0])}
                return Command(module=self.name, action="apagar_conta", args=sent)

            return close
        if isinstance(args, PayBillArgs):
            row = _find(ctx, args.bill)
            return lambda made: Command(
                module=self.name,
                action="desfazer_pagamento",
                args={"bill": str(row.id), "month": made.month},
            )
        return None

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        repo, bill = PlanningRepository(ctx.db), str(undo.args["bill"])
        row = next((row for row in repo.bills() if str(row.id) == bill), None)
        if row is None:
            return None
        if undo.action == "apagar_conta":
            return {**asdict(row), "paid": repo.has_payments(row.id)}
        paid = repo.payment(row.id, str(undo.args["month"]))
        return {"transaction": paid[0]} if paid else None

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        repo = PlanningRepository(ctx.db)
        if isinstance(args, BillArgs | ChangeBillArgs):
            row = _find(ctx, args.bill)
            return f"{row.name}, {format_brl(row.amount_cents)}, dia {row.day}"
        if isinstance(args, EditBillArgs):
            return self.describe_target(ctx, BillArgs(bill=str(args.id)))
        if isinstance(args, BudgetArgs):
            self._refuse_place(ctx, args.category)
            category = self._spelled(ctx, args.category)
            limit = repo.budgets().get(category)
            return f"{category}: {format_brl(limit) if limit else 'sem limite'}"
        if isinstance(args, FreedomArgs):
            self._refuse_empty(args)
            return freedom_text(freedom(ctx))
        return None

    @staticmethod
    def _refuse_empty(args: FreedomArgs) -> None:
        if not args.model_fields_set:
            raise JarvisError("Diga quanto tem guardado, a meta em meses ou o custo de um mês.")

    @staticmethod
    def _categories(ctx: Context) -> list[str]:
        used = TransactionRepository(ctx.db).categories()
        return [*used, *PlanningRepository(ctx.db).budgets(), *STARTER_CATEGORIES]

    @classmethod
    def _spelled(cls, ctx: Context, category: str) -> str:
        """Com a grafia que já existe: um limite para "saude" não contaria os gastos de "saúde"."""
        known = cls._categories(ctx)
        return next((name for name in known if plain(name) == plain(category)), category)

    @classmethod
    def _refuse_place(cls, ctx: Context, category: str) -> None:
        """Um limite para "iFood" nunca contaria nada: iFood é um lugar, da alimentação."""
        known = cls._categories(ctx)
        if plain(category) in map(plain, known):
            return
        belongs = guess_category(category)
        where = (
            f"Esse lugar é da categoria {belongs}: ofereça o limite nela"
            if belongs != DEFAULT_CATEGORY
            else f"As que existem: {', '.join(dict.fromkeys(known))}"
        )
        raise JarvisError(f"“{category}” não é uma categoria. {where}.")

    def pin(self, ctx: Context, args: Any, sent: dict[str, Any]) -> dict[str, Any]:
        if isinstance(args, BillArgs | PayBillArgs | ChangeBillArgs):
            return {**sent, "bill": f"#{_find(ctx, args.bill).id}"}
        return sent

    @staticmethod
    def _done(ctx: Context, message: str, month: str | None = None) -> Response[Overview]:
        return Response.success(message, overview(ctx, month or month_of(ctx.today)))

    @action(
        "panorama",
        "Orçamentos por categoria, contas fixas pagas e em aberto, comparação com o mês anterior,"
        " quanto da renda foi guardado e a meta de liberdade (reserva)",
        args=OverviewArgs,
        result=Overview,
        text_arg="month",
        needs_ok=False,
        reads=True,
    )
    def panorama(self, ctx: Context, args: OverviewArgs) -> Response[Overview]:
        data = overview(ctx, args.month or month_of(ctx.today))
        return Response.success(overview_text(data), data)

    @action(
        "em_aberto",
        "Contas fixas que vencem em breve ou venceram há pouco",
        args=NoArgs,
        result=list[Bill],
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def em_aberto(self, ctx: Context, args: NoArgs) -> Response[list[Bill]]:
        bills = open_bills(ctx)
        text = "\n".join(bill_line(b) for b in bills) or "Nenhuma conta em aberto."
        return Response.success(text, bills)

    @action(
        "definir_orcamento",
        "Define ou tira o limite de gasto por mês de uma categoria",
        args=BudgetArgs,
        result=Overview,
    )
    def definir_orcamento(self, ctx: Context, args: BudgetArgs) -> Response[Overview]:
        limit = to_cents(args.limit) if args.limit is not None else None
        category = self._spelled(ctx, args.category)
        PlanningRepository(ctx.db).set_budget(category, limit)
        if limit is None:
            return self._done(ctx, f"{category.capitalize()} ficou sem limite.")
        return self._done(ctx, f"{category.capitalize()}: até {format_brl(limit)} por mês.")

    @action(
        "nova_conta",
        "Cadastra uma conta ou receita que se repete TODO mês, com o dia do vencimento",
        args=NewBillArgs,
        result=Overview,
        needs_ok=False,
    )
    def nova_conta(self, ctx: Context, args: NewBillArgs) -> Response[Overview]:
        if INSTALLMENT.search(args.name):
            raise JarvisError(
                "Compra parcelada não é conta fixa: ela se repetiria todo mês, sem fim. Lance só a"
                " primeira parcela; as outras chegam com a fatura do cartão."
            )
        repo = PlanningRepository(ctx.db)
        month = month_of(ctx.today)
        name = args.name[0].upper() + args.name[1:]
        # Cadastrada depois do vencimento: a deste mês provavelmente já foi resolvida.
        first = month if day_in(month, args.day) >= ctx.today else shift(month, 1)
        with ctx.db.transaction():
            self._refuse_repeated(repo, name, None)
            repo.add_bill(
                BillRow(
                    0,
                    name,
                    args.kind,
                    to_cents(args.amount),
                    self._category(args),
                    args.day,
                    first,
                    args.on_card and args.kind is Kind.expense,
                )
            )
        what = "Receita fixa" if args.kind is Kind.income else "Conta fixa"
        return self._done(
            ctx,
            f"{what}: {name}, {format_brl(to_cents(args.amount))}, todo dia {args.day},"
            f" a partir de {first[5:]}/{first[:4]}.",
        )

    @staticmethod
    def _category(args: NewBillArgs) -> str:
        if args.category or args.kind is Kind.income:
            return args.category or DEFAULT_CATEGORY
        return guess_category(args.name)

    @staticmethod
    def _refuse_repeated(repo: PlanningRepository, name: str, but: int | None) -> None:
        if any(plain(b.name) == plain(name) and b.id != but for b in repo.bills()):
            raise JarvisError(f"Já existe uma conta fixa chamada {name}.")

    @action(
        "editar_conta",
        "Corrige uma conta fixa",
        args=EditBillArgs,
        result=Overview,
        for_ai=False,
    )
    def editar_conta(self, ctx: Context, args: EditBillArgs) -> Response[Overview]:
        repo = PlanningRepository(ctx.db)
        with ctx.db.transaction():
            row = _find(ctx, str(args.id))
            self._refuse_repeated(repo, args.name, row.id)
            if args.kind is row.kind:
                self._settle(ctx, row, renamed=plain(args.name) != plain(row.name))
            repo.replace_bill(
                BillRow(
                    row.id,
                    args.name,
                    args.kind,
                    to_cents(args.amount),
                    self._category(args),
                    args.day,
                    row.first_month,
                    args.on_card and args.kind is Kind.expense,
                )
            )
        return self._done(ctx, f"Conta corrigida: {args.name}.")

    @action(
        "mudar_conta",
        "Muda o valor ou o dia de uma conta ou receita FIXA: “o Spotify subiu pra 23,90”, “agora"
        " ganho 6500”",
        args=ChangeBillArgs,
        result=Overview,
    )
    def mudar_conta(self, ctx: Context, args: ChangeBillArgs) -> Response[Overview]:
        row = _find(ctx, args.bill)
        self.editar_conta(
            ctx,
            EditBillArgs(
                id=row.id,
                name=row.name,
                amount=args.amount or Decimal(row.amount_cents) / 100,
                day=args.day or row.day,
                kind=row.kind,
                category=row.category,
                on_card=row.on_card,
            ),
        )
        row = _find(ctx, str(row.id))
        return self._done(ctx, f"{row.name}: {format_brl(row.amount_cents)}, todo dia {row.day}.")

    @staticmethod
    def _settle(ctx: Context, row: BillRow, *, renamed: bool) -> None:
        """Grava os pagamentos reconhecidos pelo nome: com outro nome ou valor, deixariam de ser,
        e meses já pagos voltariam a ficar em aberto."""
        repo, money = PlanningRepository(ctx.db), TransactionRepository(ctx.db)
        month, last = row.first_month, shift(month_of(ctx.today), 1)
        while month <= last:
            bill = next((b for b in bills_in(ctx, month) if b.id == row.id), None)
            if bill and bill.transaction_id and not repo.payment(row.id, month):
                repo.pay(row.id, month, bill.transaction_id, owned=False)
                item = money.find(bill.transaction_id)
                if renamed and item:
                    repo.set_alias(place_key(item.description), row.id)
            month = shift(month, 1)

    @action(
        "encerrar_conta",
        "Encerra uma conta fixa. O que já foi pago continua nas finanças",
        args=BillArgs,
        result=Overview,
        text_arg="bill",
    )
    def encerrar_conta(self, ctx: Context, args: BillArgs) -> Response[Overview]:
        row = _find(ctx, args.bill)
        PlanningRepository(ctx.db).archive_bill(row.id)
        return self._done(ctx, f"Conta encerrada: {row.name}.")

    @action(
        "apagar_conta",
        "Apaga uma conta fixa cadastrada por engano, que nunca foi paga",
        args=BillArgs,
        result=Overview,
        text_arg="bill",
        for_ai=False,
    )
    def apagar_conta(self, ctx: Context, args: BillArgs) -> Response[Overview]:
        repo = PlanningRepository(ctx.db)
        with ctx.db.transaction():
            row = _find(ctx, args.bill)
            if repo.has_payments(row.id):
                raise JarvisError(f"{row.name} já teve pagamento. Encerre a conta em Finanças.")
            repo.remove_bill(row.id)
        return self._done(ctx, f"Conta apagada: {row.name}.")

    @action(
        "pagar_conta",
        "Marca uma conta FIXA já cadastrada como paga (ou uma receita fixa como recebida)."
        " Já registra o gasto: não chame financas_add junto",
        args=PayBillArgs,
        result=Overview,
        text_arg="bill",
        needs_ok=False,
    )
    def pagar_conta(self, ctx: Context, args: PayBillArgs) -> Response[Overview]:
        day = args.date or ctx.today
        if day > ctx.today:
            raise JarvisError("Esse dia ainda não chegou.")
        with ctx.db.transaction():
            row = _find(ctx, args.bill)
            month = args.month or self._month_to_pay(ctx, row, day)
            bill = next((b for b in bills_in(ctx, month, also=row.id) if b.id == row.id), None)
            if bill is not None and bill.paid_cents is not None:
                raise JarvisError(f"{row.name} de {month[5:]}/{month[:4]} já está paga.")
            item = TransactionRepository(ctx.db).add(
                row.kind,
                to_cents(args.amount) if args.amount is not None else row.amount_cents,
                row.name,
                row.category,
                day,
                ctx.now,
            )
            PlanningRepository(ctx.db).pay(row.id, month, item.id, owned=True)
        verb = "recebida" if row.kind is Kind.income else "paga"
        return self._done(ctx, f"{row.name} {verb}: {format_brl(item.amount_cents)}.", month)

    @action(
        "ligar_pagamento",
        "Diz que um lançamento que já existe pagou uma conta fixa. Vale para os próximos meses",
        args=LinkBillArgs,
        result=Overview,
        for_ai=False,
    )
    def ligar_pagamento(self, ctx: Context, args: LinkBillArgs) -> Response[Overview]:
        repo = PlanningRepository(ctx.db)
        with ctx.db.transaction():
            row = _find(ctx, args.bill)
            item = TransactionRepository(ctx.db).find(args.transaction_id)
            if item is None or item.kind is not row.kind:
                raise JarvisError("Esse lançamento não serve para esta conta.")
            month = month_paid(row.day, item.date)
            if repo.payment(row.id, month) or item.id in repo.linked():
                raise JarvisError("Essa conta ou esse lançamento já está ligado a outro.")
            repo.refuse(row.id, item.id, refused=False)
            repo.pay(row.id, month, item.id, owned=False)
            repo.set_alias(place_key(item.description), row.id)
        return self._done(ctx, f"{row.name} paga: {format_brl(item.amount_cents)}.", month)

    @action(
        "desfazer_pagamento",
        "Reabre uma conta fixa do mês. Um lançamento que já existia antes continua nas finanças",
        args=BillMonthArgs,
        result=Overview,
        for_ai=False,
    )
    def desfazer_pagamento(self, ctx: Context, args: BillMonthArgs) -> Response[Overview]:
        repo, money = PlanningRepository(ctx.db), TransactionRepository(ctx.db)
        month = args.month or month_of(ctx.today)
        with ctx.db.transaction():
            row = _find(ctx, args.bill)
            bill = next((b for b in bills_in(ctx, month) if b.id == row.id), None)
            if bill is None or bill.transaction_id is None:
                raise JarvisError(f"{row.name} não está paga em {month[5:]}/{month[:4]}.")
            payment = repo.payment(row.id, month)
            item = money.find(bill.transaction_id)
            assert item is not None
            if payment and payment[1]:
                money.remove(item.id)
                return self._done(ctx, f"{row.name} em aberto. O lançamento saiu.", month)
            repo.unpay(row.id, month)
            repo.forget_alias(place_key(item.description), row.id)
            repo.refuse(row.id, item.id)
        return self._done(ctx, f"{row.name} em aberto. O lançamento continua nas finanças.", month)

    @staticmethod
    def _month_to_pay(ctx: Context, row: BillRow, day: date) -> str:
        """Paga hoje: a mais antiga que pede atenção. Senão, a do vencimento mais perto do dia do
        pagamento; e, se ela já está paga, a seguinte, quando vence logo."""
        waiting = next((b.month for b in open_bills(ctx) if b.id == row.id), None)
        if waiting and day == ctx.today:
            return waiting
        near = month_paid(row.day, day)
        months = [near, month_of(day)]
        if day <= day_in(after := shift(month_of(day), 1), row.day) <= day + EARLY:
            months.append(after)
        # Primeiro os meses em que a conta já vale; depois, um de antes do cadastro.
        for also in (None, row.id):
            for month in months:
                bills = bills_in(ctx, month, also=also)
                if any(b.id == row.id and b.paid_cents is None for b in bills):
                    return month
        return near

    @action(
        "atualizar_liberdade",
        "Atualiza quanto a pessoa tem guardado, a meta em meses de vida ou o custo de um mês",
        args=FreedomArgs,
        result=Overview,
    )
    def atualizar_liberdade(self, ctx: Context, args: FreedomArgs) -> Response[Overview]:
        self._refuse_empty(args)
        repo = PlanningRepository(ctx.db)
        with ctx.db.transaction():
            goal, cost = repo.settings()
            if "goal_months" in args.model_fields_set:
                goal = args.goal_months
            if "monthly_cost" in args.model_fields_set:
                cost = to_cents(args.monthly_cost) if args.monthly_cost is not None else None
            repo.save_settings(goal, cost)
            if args.reserve is not None:
                repo.set_reserve(ctx.today, to_cents(args.reserve))
        return self._done(ctx, freedom_text(freedom(ctx)))

    @action(
        "desfazer_reserva",
        "Tira o valor guardado que foi anotado num dia. Volta a valer o anterior",
        args=ReserveDayArgs,
        result=Overview,
        for_ai=False,
    )
    def desfazer_reserva(self, ctx: Context, args: ReserveDayArgs) -> Response[Overview]:
        if not PlanningRepository(ctx.db).remove_reserve(args.date):
            raise JarvisError("Nenhum valor foi anotado nesse dia.")
        return self._done(ctx, freedom_text(freedom(ctx)))
