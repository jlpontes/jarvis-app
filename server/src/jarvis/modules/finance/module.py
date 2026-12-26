"""Módulo "financas": gastos e receitas em centavos, com resumo por mês e categoria."""

from collections.abc import Callable, Sequence
from typing import Any

from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.modules.finance import migrations
from jarvis.modules.finance.find import find, found_text
from jarvis.modules.finance.models import (
    DEFAULT_CATEGORY,
    STARTER_CATEGORIES,
    AddTransactionArgs,
    EditTransactionArgs,
    FindArgs,
    Found,
    Kind,
    MonthArgs,
    MonthSummary,
    NoArgs,
    Transaction,
    TransactionIdArgs,
)
from jarvis.modules.finance.money import format_brl, to_cents
from jarvis.modules.finance.places import guess_category, place_key
from jarvis.modules.finance.repository import TransactionRepository

_KIND_LABEL = {Kind.expense: "Gasto", Kind.income: "Receita"}


def _line(item: Transaction) -> str:
    sign = "-" if item.kind is Kind.expense else "+"
    amount = format_brl(item.amount_cents)
    return f"#{item.id} {item.date:%d/%m} {sign}{amount} {item.description} ({item.category})"


def _summary_text(item: Transaction, verb: str) -> str:
    return (
        f"{_KIND_LABEL[item.kind]} #{item.id} {verb}: {format_brl(item.amount_cents)},"
        f" {item.description} ({item.category}, {item.date:%d/%m})"
    )


def category_for(repo: TransactionRepository, kind: Kind, description: str) -> str:
    """A última que a pessoa usou no mesmo lugar ou, num gasto, a provável pelo nome."""
    key = place_key(description)
    for name, category in repo.last_categories(kind):
        if category != DEFAULT_CATEGORY and place_key(name) == key:
            return category
    return guess_category(description) if kind is Kind.expense else DEFAULT_CATEGORY


class FinanceModule(Module):
    name = "financas"

    def __init__(self, linked: Sequence[Callable[[Context], set[int]]] = ()) -> None:
        self._linked = linked  # os lançamentos que vieram de um arquivo do banco

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    @staticmethod
    def _get(ctx: Context, transaction_id: int) -> Transaction:
        item = TransactionRepository(ctx.db).find(transaction_id)
        if item is None:
            raise JarvisError(f"Lançamento #{transaction_id} não encontrado.")
        return item

    @staticmethod
    def _month(ctx: Context, args: MonthArgs) -> str:
        return args.month or f"{ctx.today:%Y-%m}"

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if action != "add":
            return None
        return lambda made: Command(module=self.name, action="remover", args={"id": made.id})

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        item = TransactionRepository(ctx.db).find(int(str(undo.args["id"])))
        if item is None:
            return None
        # Um extrato ou uma fatura confirmou este gasto: ele é de verdade.
        confirmed = any(item.id in linked(ctx) for linked in self._linked)
        return {**item.model_dump(mode="json"), "confirmed": confirmed}

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, TransactionIdArgs | EditTransactionArgs):
            return _line(self._get(ctx, args.id))
        return None

    @action(
        "add",
        "Registra um gasto (expense) ou uma receita (income), com valor em reais",
        args=AddTransactionArgs,
        result=Transaction,
        text_arg="description",
        needs_ok=False,
    )
    def add(self, ctx: Context, args: AddTransactionArgs) -> Response[Transaction]:
        repo = TransactionRepository(ctx.db)
        item = repo.add(
            args.kind,
            to_cents(args.amount),
            args.description,
            args.category or category_for(repo, args.kind, args.description),
            args.date or ctx.today,
            ctx.now,
        )
        verb = "registrado" if item.kind is Kind.expense else "registrada"
        return Response.success(_summary_text(item, verb), item)

    @action(
        "listar",
        "Lista os gastos e receitas de um mês (padrão: mês atual)",
        args=MonthArgs,
        result=list[Transaction],
        text_arg="month",
        needs_ok=False,
        reads=True,
    )
    def listar(self, ctx: Context, args: MonthArgs) -> Response[list[Transaction]]:
        month = self._month(ctx, args)
        items = TransactionRepository(ctx.db).list_month(month)
        if not items:
            return Response.success(f"Nenhum lançamento em {month}.", [])
        return Response.success("\n".join(_line(item) for item in items), items)

    @action(
        "buscar",
        "Soma os gastos (ou receitas) com um lugar, palavra ou categoria em um ou VÁRIOS meses:"
        " total, média, mês a mês, o maior e o último",
        args=FindArgs,
        result=Found,
        text_arg="text",
        needs_ok=False,
        reads=True,
    )
    def buscar(self, ctx: Context, args: FindArgs) -> Response[Found]:
        data = find(ctx, args)
        return Response.success(found_text(ctx, data), data)

    @action(
        "resumo",
        "Resumo de um mês: receitas, gastos, saldo e total gasto por categoria",
        args=MonthArgs,
        result=MonthSummary,
        text_arg="month",
        needs_ok=False,
        reads=True,
    )
    def resumo(self, ctx: Context, args: MonthArgs) -> Response[MonthSummary]:
        month = self._month(ctx, args)
        repo = TransactionRepository(ctx.db)
        income, expense = repo.total(month, Kind.income), repo.total(month, Kind.expense)
        summary = MonthSummary(
            month=month,
            income_cents=income,
            expense_cents=expense,
            balance_cents=income - expense,
            categories=repo.expenses_by_category(month),
        )
        lines = [
            f"{month}: receitas {format_brl(income)}, gastos {format_brl(expense)},"
            f" saldo {format_brl(income - expense)}"
        ]
        lines += [f"  {c.category}: {format_brl(c.total_cents)}" for c in summary.categories]
        return Response.success("\n".join(lines), summary)

    @action(
        "categorias",
        "Lista as categorias já usadas e as sugeridas",
        args=NoArgs,
        result=list[str],
        needs_ok=False,
        reads=True,
    )
    def categorias(self, ctx: Context, args: NoArgs) -> Response[list[str]]:
        used = TransactionRepository(ctx.db).categories()
        names = list(dict.fromkeys([*used, *STARTER_CATEGORIES]))
        return Response.success(", ".join(names), names)

    @action(
        "editar",
        "Corrige valor, descrição, categoria, tipo ou data de um lançamento",
        args=EditTransactionArgs,
        result=Transaction,
        text_arg="id",
    )
    def editar(self, ctx: Context, args: EditTransactionArgs) -> Response[Transaction]:
        item = self._get(ctx, args.id)
        changed = args.model_fields_set - {"id"}
        if not changed:
            raise JarvisError("Nada para editar. Mande valor, descrição, categoria, tipo ou data.")
        if any(getattr(args, field) is None for field in changed):
            raise JarvisError("Os campos de um lançamento não podem ficar vazios.")
        updates: dict[str, Any] = {f: getattr(args, f) for f in changed if f != "amount"}
        if args.amount is not None:
            updates["amount_cents"] = to_cents(args.amount)
        updated = item.model_copy(update=updates)
        TransactionRepository(ctx.db).replace(updated)
        return Response.success(_summary_text(updated, "corrigido"), updated)

    @action(
        "remover",
        "Apaga um lançamento",
        args=TransactionIdArgs,
        result=Transaction,
        text_arg="id",
    )
    def remover(self, ctx: Context, args: TransactionIdArgs) -> Response[Transaction]:
        item = self._get(ctx, args.id)
        TransactionRepository(ctx.db).remove(item.id)
        return Response.success(_summary_text(item, "apagado"), item)
