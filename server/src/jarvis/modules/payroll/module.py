"""Módulo "salario": do bruto e das horas ao líquido, e o valor que caiu de verdade.

A conta é uma estimativa: quem manda é o holerite. Nada aqui vira lançamento em Finanças.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Any

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.finance.models import Kind
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.investments.models import InvestmentKind
from jarvis.modules.investments.repository import InvestmentRepository
from jarvis.modules.payroll import migrations
from jarvis.modules.payroll.models import (
    FixedIncome,
    IncomeArgs,
    Line,
    LineKind,
    MonthArgs,
    PaidMonth,
    Paycheck,
    Payroll,
    PayrollArgs,
    PayslipArgs,
    PensionPlan,
    Terms,
    TermsArgs,
    minutes_of,
)
from jarvis.modules.payroll.repository import MonthRow, PayrollRepository
from jarvis.modules.payroll.rules import (
    divisor,
    expected_minutes,
    hours_effect,
    income_tax,
    inss,
    table_for,
)
from jarvis.modules.planning.models import EditBillArgs, NewBillArgs
from jarvis.modules.planning.module import PlanningModule
from jarvis.modules.planning.plan import month_of
from jarvis.modules.planning.repository import BillRow, PlanningRepository


def _clock(minutes: int) -> str:
    hours, rest = divmod(abs(minutes), 60)
    return f"{hours}h{rest:02d}" if rest else f"{hours}h"


def _name(month: str) -> str:
    return f"{month[5:]}/{month[:4]}"


def paycheck(terms: Terms, row: MonthRow) -> Paycheck:
    guessed = expected_minutes(row.month, terms.weekly_hours)
    expected = guessed if row.expected_minutes is None else row.expected_minutes
    worked = expected if row.worked_minutes is None else row.worked_minutes
    special = min(row.special_minutes, worked) if row.worked_minutes is not None else 0
    lines = [Line(kind=LineKind.gross, name="Salário bruto", amount_cents=terms.gross_cents)]

    def add(kind: LineKind, name: str, cents: int) -> None:
        if cents:
            lines.append(Line(kind=kind, name=name, amount_cents=cents))

    if terms.pays_extra:
        effect = hours_effect(
            row.month,
            terms.gross_cents,
            terms.weekly_hours,
            terms.extra_rate,
            expected,
            worked,
            special,
        )
        more, less = _clock(effect.extra_minutes), _clock(effect.missing_minutes)
        add(LineKind.extra, f"Hora extra, {more} com {terms.extra_rate}%", effect.extra)
        add(LineKind.special, f"Domingo e feriado, {_clock(special)} em dobro", effect.special)
        add(LineKind.rest, "Descanso semanal sobre as extras", effect.rest)
        add(LineKind.missing, f"Horas a menos, {less}", -effect.missing)
    table = table_for(int(row.month[:4]))
    discounts = _discounts(terms, sum(line.amount_cents for line in lines), row.month)
    lines += discounts
    usual = terms.gross_cents + sum(
        line.amount_cents for line in _discounts(terms, terms.gross_cents, row.month)
    )
    return Paycheck(
        month=row.month,
        terms=terms,
        hour_cents=round(terms.gross_cents / divisor(terms.weekly_hours)),
        expected_minutes=expected,
        expected_guessed=row.expected_minutes is None,
        worked_minutes=row.worked_minutes,
        special_minutes=special,
        balance_minutes=worked - expected,
        lines=lines,
        net_cents=sum(line.amount_cents for line in lines),
        usual_net_cents=usual,
        actual_cents=row.actual_cents,
        table_year=table.year,
    )


def _discounts(terms: Terms, earned: int, month: str) -> list[Line]:
    """`earned`: o bruto já com as extras e as horas a menos."""
    table = table_for(int(month[:4]))
    pension = terms.pension_cents or 0
    if terms.pension_rate:  # sobre o salário, sem as extras
        pension = (terms.gross_cents * terms.pension_rate + 5000) // 10000
    social = inss(earned, table) if terms.taxed else 0
    tax = income_tax(earned, social + pension, terms.dependents, table) if terms.taxed else 0
    found = [
        (LineKind.inss, "INSS", social),
        (LineKind.pension, "Previdência privada", pension),
        (LineKind.tax, "Imposto de renda", tax),
        (LineKind.other, "Outros descontos", terms.other_cents),
    ]
    return [Line(kind=k, name=name, amount_cents=-cents) for k, name, cents in found if cents]


def _gap_text(actual: int, estimated: int) -> str:
    gap = actual - estimated
    if gap == 0:
        return "igual à estimativa"
    return f"{format_brl(abs(gap))} {'a mais' if gap > 0 else 'a menos'} que a estimativa"


def _saved_text(data: Paycheck) -> str:
    if data.actual_cents is None:
        return f"Salário de {_name(data.month)}: {format_brl(data.net_cents)} líquidos, estimados."
    gap = _gap_text(data.actual_cents, data.net_cents)
    return f"Salário de {_name(data.month)}: caiu {format_brl(data.actual_cents)}, {gap}."


def paycheck_text(data: Paycheck) -> str:
    lines = [f"Salário de {_name(data.month)}, ESTIMADO: {format_brl(data.net_cents)} líquidos."]
    if data.actual_cents is not None:
        gap = _gap_text(data.actual_cents, data.net_cents)
        lines = [
            f"Salário de {_name(data.month)}: caiu {format_brl(data.actual_cents)}, valor REAL"
            f" informado pela pessoa, {gap} de {format_brl(data.net_cents)}."
        ]
    lines += [f"- {line.name}: {format_brl(line.amount_cents)}" for line in data.lines]
    if data.worked_minutes is None:
        lines.append(f"Horas feitas não informadas; esperadas: {_clock(data.expected_minutes)}.")
    else:
        side = "a mais" if data.balance_minutes >= 0 else "a menos"
        bank = "" if data.terms.pays_extra else ", no banco de horas, sem mudar o salário"
        lines.append(
            f"Horas: {_clock(data.worked_minutes)} de {_clock(data.expected_minutes)},"
            f" {_clock(data.balance_minutes)} {side}{bank}."
        )
    if data.terms.taxed and data.table_year != int(data.month[:4]):
        lines.append(f"Contas com as tabelas de INSS e imposto de {data.table_year}.")
    return "\n".join(lines)


class PayrollModule(Module):
    name = "salario"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        repo = PayrollRepository(ctx.db)
        if isinstance(args, TermsArgs):
            now = repo.terms_for(args.from_month or month_of(ctx.today))
            self._merged(args, now, "")  # o que falta aparece antes do ok, e não depois
            return f"Salário bruto: {format_brl(now.gross_cents)}" if now else None
        if isinstance(args, MonthArgs):
            self._need_terms(repo, args.month or month_of(ctx.today))
            return f"Salário de {_name(args.month or month_of(ctx.today))}"
        return None

    def pin(self, ctx: Context, args: Any, sent: dict[str, Any]) -> dict[str, Any]:
        if isinstance(args, MonthArgs):  # aprovado depois da virada, ainda é o mesmo mês
            return {**sent, "month": args.month or month_of(ctx.today)}
        return sent

    @staticmethod
    def _need_terms(repo: PayrollRepository, month: str) -> Terms:
        terms = repo.terms_for(month)
        if terms is None:
            raise JarvisError("Falta o salário bruto. Informe em Finanças → Salário.")
        return terms

    @staticmethod
    def _merged(args: TermsArgs, now: Terms | None, month: str) -> Terms:
        gross = to_cents(args.gross) if args.gross else now.gross_cents if now else None
        weekly = args.weekly_hours or (now.weekly_hours if now else None)
        if gross is None:
            raise JarvisError("Diga o salário bruto por mês.")
        if weekly is None:
            raise JarvisError(
                "Diga também quantas horas por semana tem o contrato (44, 40...): é o que dá o"
                " valor da hora."
            )

        def kept[T](sent: T | None, field: str, default: T) -> T:
            return sent if sent is not None else getattr(now, field) if now else default

        rate, cents = (now.pension_rate, now.pension_cents) if now else (None, None)
        if args.pension_percent is not None:
            rate, cents = int(args.pension_percent * 100), None
        elif args.pension is not None:
            rate, cents = None, to_cents(args.pension) or None
        return Terms(
            from_month=month,
            gross_cents=gross,
            weekly_hours=weekly,
            taxed=kept(args.taxed, "taxed", True),
            dependents=kept(args.dependents, "dependents", 0),
            pension_rate=rate,
            pension_cents=cents,
            other_cents=kept(
                to_cents(args.other) if args.other is not None else None, "other_cents", 0
            ),
            pays_extra=kept(args.pays_extra, "pays_extra", True),
            extra_rate=kept(args.extra_rate, "extra_rate", 50),
        )

    @staticmethod
    def _payroll(ctx: Context, month: str) -> Payroll:
        repo = PayrollRepository(ctx.db)
        terms = repo.terms_for(month)
        paid: list[PaidMonth] = []
        for row in repo.paid():
            then = repo.terms_for(row.month)
            if then is not None and row.actual_cents is not None:
                net = paycheck(then, row).net_cents
                paid.append(
                    PaidMonth(month=row.month, net_cents=net, actual_cents=row.actual_cents)
                )
        fixed = PayrollModule._income(ctx)
        return Payroll(
            current=paycheck(terms, repo.month(month)) if terms else None,
            paid=paid,
            fixed_income=FixedIncome(
                id=fixed.id,
                name=fixed.name,
                amount_cents=fixed.amount_cents,
                category=fixed.category,
                day=fixed.day,
            )
            if fixed
            else None,
            pension_plan=PayrollModule._pension_plan(ctx),
        )

    @staticmethod
    def _income(ctx: Context) -> BillRow | None:
        """A receita ligada a este salário; sem ligação, a que tem "salário" no nome."""
        incomes = [b for b in PlanningRepository(ctx.db).bills() if b.kind is Kind.income]
        linked = PayrollRepository(ctx.db).income_bill()
        return next((b for b in incomes if b.id == linked), None) or next(
            (b for b in incomes if "salario" in plain(b.name)), None
        )

    @staticmethod
    def _pension_plan(ctx: Context) -> PensionPlan | None:
        repo = InvestmentRepository(ctx.db)
        pensions = [row for row in repo.all() if row.kind is InvestmentKind.pension]
        if len(pensions) != 1:
            return None
        plans = repo.plans().get(pensions[0].id)
        now = plans[-1] if plans else None
        return PensionPlan(
            id=pensions[0].id,
            name=pensions[0].name,
            own_cents=now.own_cents if now else 0,
            company_cents=now.company_cents if now else 0,
            day=now.day if now else None,
        )

    def _done(self, ctx: Context, month: str) -> Response[Payroll]:
        data = self._payroll(ctx, month)
        assert data.current is not None
        return Response.success(_saved_text(data.current), data)

    @action(
        "ver",
        "Salário do mês: bruto, hora extra, descontos (INSS, previdência, imposto de renda) e o"
        " líquido estimado ou o real",
        args=PayrollArgs,
        result=Payroll,
        text_arg="month",
        needs_ok=False,
        reads=True,
    )
    def ver(self, ctx: Context, args: PayrollArgs) -> Response[Payroll]:
        data = self._payroll(ctx, args.month or month_of(ctx.today))
        if data.current is None:
            text = "Falta o salário bruto e as horas por semana do contrato."
            return Response.success(text, data)
        return Response.success(paycheck_text(data.current), data)

    @action(
        "definir",
        "Guarda o salário BRUTO e o que desconta dele: “meu bruto é 8 mil, 40 horas por semana”,"
        " “a previdência leva 5%”. Só os campos ditos mudam",
        args=TermsArgs,
        result=Payroll,
    )
    def definir(self, ctx: Context, args: TermsArgs) -> Response[Payroll]:
        month = args.from_month or month_of(ctx.today)
        repo = PayrollRepository(ctx.db)
        repo.save_terms(self._merged(args, repo.terms_for(month), month))
        return self._done(ctx, month)

    @action(
        "simular",
        "Calcula o líquido de um salário bruto sem guardar nada",
        args=TermsArgs,
        result=Paycheck,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def simular(self, ctx: Context, args: TermsArgs) -> Response[Paycheck]:
        month = args.from_month or month_of(ctx.today)
        data = paycheck(self._merged(args, None, month), MonthRow(month))
        return Response.success(f"{format_brl(data.net_cents)} líquidos, estimados.", data)

    @action(
        "receita",
        "Cadastra o salário como receita fixa: guarda o bruto e os descontos e usa o líquido",
        args=IncomeArgs,
        result=Payroll,
        for_ai=False,
    )
    def receita(self, ctx: Context, args: IncomeArgs) -> Response[Payroll]:
        month = month_of(ctx.today)
        repo, planning = PayrollRepository(ctx.db), PlanningModule()
        with ctx.db.transaction():  # o salário e a receita, ou nenhum dos dois
            start = args.from_month or month
            repo.save_terms(self._merged(args, repo.terms_for(start), start))
            net = paycheck(self._need_terms(repo, month), MonthRow(month)).usual_net_cents
            if net <= 0:
                raise JarvisError("Os descontos passam do salário bruto. Confira os valores.")
            values = NewBillArgs(
                name=args.name,
                amount=Decimal(net) / 100,
                day=args.day,
                kind=Kind.income,
                category=args.category,
            )
            if args.bill:
                planning.editar_conta(ctx, EditBillArgs(id=args.bill, **values.model_dump()))
                repo.link_income(args.bill)
            else:
                known = {b.id for b in PlanningRepository(ctx.db).bills()}
                planning.nova_conta(ctx, values)
                bills = PlanningRepository(ctx.db).bills()
                repo.link_income(next(b.id for b in bills if b.id not in known))
        text = f"Receita fixa: {args.name}, {format_brl(net)} líquidos, todo dia {args.day}."
        return Response.success(text, self._payroll(ctx, month))

    @action(
        "holerite",
        "Guarda o salário lido de um holerite e o valor que caiu naquele mês",
        args=PayslipArgs,
        result=Payroll,
        for_ai=False,
    )
    def holerite(self, ctx: Context, args: PayslipArgs) -> Response[Payroll]:
        month = args.month or month_of(ctx.today)
        start = args.from_month or month
        repo = PayrollRepository(ctx.db)
        with ctx.db.transaction():  # o combinado e o que caiu, ou nenhum dos dois
            repo.save_terms(self._merged(args, repo.terms_for(start), start))
            if args.actual is not None:
                self._need_terms(repo, month)
                repo.save_month(replace(repo.month(month), actual_cents=to_cents(args.actual)))
        return self._done(ctx, month if repo.terms_for(month) else start)

    @action(
        "mes",
        "Anota do salário de um mês as horas feitas (“fiz 172 horas em dezembro”), as esperadas ou"
        " o valor real que caiu na conta, para corrigir a estimativa",
        args=MonthArgs,
        result=Payroll,
    )
    def mes(self, ctx: Context, args: MonthArgs) -> Response[Payroll]:
        month, sent = args.month or month_of(ctx.today), args.model_fields_set
        repo = PayrollRepository(ctx.db)
        self._need_terms(repo, month)
        row = repo.month(month)
        if "worked" in sent:
            row = replace(row, worked_minutes=minutes_of(args.worked))
        if "expected" in sent:
            row = replace(row, expected_minutes=minutes_of(args.expected))
        if "special" in sent:
            row = replace(row, special_minutes=minutes_of(args.special) or 0)
        if "actual" in sent:
            cents = to_cents(args.actual) if args.actual is not None else None
            row = replace(row, actual_cents=cents)
        if row.special_minutes > (row.worked_minutes or 0):
            raise JarvisError("As horas de domingo e feriado fazem parte das horas feitas.")
        repo.save_month(row)
        return self._done(ctx, month)
