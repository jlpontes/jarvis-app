"""O que o Jarvis percebe no dinheiro. Também sem IA: cada regra cabe numa frase."""

from collections import defaultdict
from collections.abc import Iterator
from datetime import timedelta
from statistics import median

from jarvis.core.command import Command
from jarvis.core.module import Context
from jarvis.core.text import WEEKDAYS
from jarvis.modules.accounts.repository import AccountsRepository
from jarvis.modules.cards.repository import CardsRepository
from jarvis.modules.finance.models import Kind, Transaction
from jarvis.modules.finance.money import format_brl
from jarvis.modules.finance.places import (
    is_installment,
    is_subscription,
    merchant_of,
    place_key,
    resembles,
)
from jarvis.modules.finance.repository import TransactionRepository
from jarvis.modules.investments.models import InvestmentKind
from jarvis.modules.investments.module import InvestmentsModule
from jarvis.modules.investments.repository import InvestmentRepository
from jarvis.modules.planning.module import INSTALLMENT
from jarvis.modules.planning.plan import LATE, bills_in, day_in, month_of, shift
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.suggestions.offers import Offer
from jarvis.modules.training.repository import TrainingRepository

IN_A_ROW = 3  # meses seguidos até parecer conta fixa
VARIES = 0.15
SPREAD = 7  # dias entre o mais cedo e o mais tarde do mês
OLD = timedelta(days=30)
OLD_TRAINING = timedelta(days=10)
# O arquivo da próxima fatura costuma sair uns 23 dias depois do último vencimento.
NEXT_FILE = timedelta(days=23)
GAVE_UP = timedelta(days=75)
# O extrato pode vir quando a pessoa quiser: um por mês basta.
NEXT_ACCOUNT, GAVE_UP_ACCOUNT = timedelta(days=35), timedelta(days=100)


def _planning(action: str, **args: str | int | bool) -> Command:
    return Command(module="planejamento", action=action, args=dict(args))


def known_payment(ctx: Context) -> Iterator[Offer]:
    """Um lançamento com o valor exato de uma conta aberta, mas com outro nome."""
    now = month_of(ctx.today)
    for bill in [*bills_in(ctx, shift(now, -1)), *bills_in(ctx, now)]:
        if (found := bill.lookalike) and ctx.today - LATE <= bill.due_date:
            yield Offer(
                key=f"pay:{bill.id}:{found.id}",
                title=f"“{found.description}”, {format_brl(found.amount_cents)}, é {bill.name}?",
                detail="O valor é o mesmo. Se for, a conta fica paga e eu reconheço nos próximos"
                " meses.",
                accept="É essa",
                commands=[_planning("ligar_pagamento", bill=str(bill.id), transaction_id=found.id)],
                undo=[_planning("desfazer_pagamento", bill=str(bill.id), month=bill.month)],
            )


def _in_a_row(items: list[Transaction]) -> bool:
    """Uma vez por mês, quase o mesmo valor e quase no mesmo dia."""
    last = items[-IN_A_ROW:]
    months = [month_of(t.date) for t in items]
    if len(last) < IN_A_ROW or len(set(months)) < len(months):
        return False
    if months[-IN_A_ROW:] != [shift(months[-1], i) for i in range(1 - IN_A_ROW, 1)]:
        return False
    usual = median(t.amount_cents for t in last)
    days = [t.date.day for t in last]
    return (
        all(abs(t.amount_cents - usual) <= usual * VARIES for t in last)
        and max(days) - min(days) <= SPREAD
    )


def monthly(ctx: Context) -> Iterator[Offer]:
    """Um gasto que se repete todo mês, ou uma assinatura no cartão, sem conta fixa."""
    planning = PlanningRepository(ctx.db)
    # Uma conta que a pessoa encerrou também já foi respondida.
    known_names = [b.name for b in planning.bills()] + planning.ended()
    known = planning.linked()
    aliases = planning.aliases()
    on_card = CardsRepository(ctx.db).attached()
    now = month_of(ctx.today)
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for item in TransactionRepository(ctx.db).since(day_in(shift(now, -IN_A_ROW), 1)):
        if item.kind is Kind.expense and not is_installment(item.description):
            groups[place_key(item.description)].append(item)
    for key, items in groups.items():
        last = items[-1]
        subscription = last.id in on_card and is_subscription(last.description)
        if month_of(last.date) < shift(now, -1) or not (subscription or _in_a_row(items)):
            continue
        if key in aliases or any(t.id in known for t in items):
            continue
        name = merchant_of(last.description)[1][:80].strip()
        if not name or INSTALLMENT.search(name) or any(resembles(b, name) for b in known_names):
            continue
        amount = format_brl(last.amount_cents)
        args: dict[str, str | int | bool] = {
            "name": name,
            "amount": f"{last.amount_cents / 100:.2f}",
            "day": last.date.day,
            "category": last.category,
            "on_card": last.id in on_card,
        }
        where = " no cartão" if last.id in on_card else ""
        yield Offer(
            key=f"bill:{key}",
            title=f"{name} parece {'uma assinatura' if subscription else 'uma conta fixa'}",
            detail=f"{amount}{where}, perto do dia {last.date.day}. Contar com isso todo mês?",
            accept="Contar",
            commands=[_planning("nova_conta", **args)],
            undo=[_planning("encerrar_conta", bill=name)],
        )


def income_due(ctx: Context) -> Iterator[Offer]:
    """O dia de uma receita fixa chegou e ela ainda não foi registrada."""
    now = month_of(ctx.today)
    for bill in [*bills_in(ctx, shift(now, -1)), *bills_in(ctx, now)]:
        if bill.kind is not Kind.income or bill.paid_cents is not None:
            continue
        if bill.lookalike:  # já entrou com outro nome: a pergunta certa é se é este
            continue
        if ctx.today - LATE <= bill.due_date <= ctx.today:
            day = f"{WEEKDAYS[bill.due_date.weekday()]}, {bill.due_date:%d/%m}"
            yield Offer(
                key=f"income:{bill.id}:{bill.month}",
                title=f"{bill.name} já entrou?",
                detail=f"{format_brl(bill.amount_cents)}, previsto para {day}. Registro nesse dia.",
                accept="Recebi",
                commands=[
                    _planning(
                        "pagar_conta",
                        bill=str(bill.id),
                        month=bill.month,
                        date=bill.due_date.isoformat(),
                    )
                ],
                undo=[_planning("desfazer_pagamento", bill=str(bill.id), month=bill.month)],
            )


def new_statement(ctx: Context) -> Iterator[Offer]:
    """A próxima fatura de um cartão conhecido provavelmente já fechou."""
    seen: set[str] = set()
    for last in CardsRepository(ctx.db).statements():
        if last.card in seen:
            continue
        seen.add(last.card)
        if NEXT_FILE <= ctx.today - last.due_date <= GAVE_UP:
            yield Offer(
                key=f"statement:{last.card}:{last.due_date}",
                title=f"A nova fatura {last.card} já deve ter saído",
                detail=f"A última que você trouxe venceu em {last.due_date:%d/%m}.",
                accept="Trazer",
                link="/faturas",
            )


def new_account_file(ctx: Context) -> Iterator[Offer]:
    """Faz mais de um mês que o extrato de uma conta não vem."""
    seen: set[str] = set()
    for last in AccountsRepository(ctx.db).imports():  # do mais novo para o mais antigo
        if last.account in seen:
            continue
        seen.add(last.account)
        if NEXT_ACCOUNT <= ctx.today - last.last_day <= GAVE_UP_ACCOUNT:
            yield Offer(
                key=f"account:{last.account}:{last.last_day}",
                title=f"Trazer o extrato {last.account} de novo?",
                detail=f"O último vai até {last.last_day:%d/%m}. O que já veio não se repete.",
                accept="Trazer",
                link="/extrato",
            )


def check_investments(ctx: Context) -> Iterator[Offer]:
    """O saldo estimado se afasta do real: uma vez por mês vale conferir."""
    repo = InvestmentRepository(ctx.db)
    moves = repo.moves()
    old = [
        row.name
        for row in repo.all()
        if moves.get(row.id) and ctx.today - max(m.date for m in moves[row.id]) > OLD
    ]
    if old:
        yield Offer(
            key="check",
            title="Vale conferir seus investimentos",
            detail=f"Sem novidade há mais de um mês: {', '.join(old)}.",
            accept="Conferir",
            link="/investimentos",
            again=7,
        )


def training_backup(ctx: Context) -> Iterator[Offer]:
    """Quem trouxe os treinos uma vez quer vê-los em dia."""
    exported = TrainingRepository(ctx.db).imported()[1]
    if exported is None:
        return
    day = exported.astimezone(ctx.tz).date()
    if OLD_TRAINING < ctx.today - day <= GAVE_UP:
        yield Offer(
            key=f"training:{day}",
            title="Seus treinos aqui estão velhos",
            detail=f"O último backup do GymApp é de {day:%d/%m}. Deixe um novo na pasta"
            " Jarvis-entrada, ou traga por aqui.",
            accept="Trazer",
            link="/treino",
            again=7,
        )


def reserve_from_investments(ctx: Context) -> Iterator[Offer]:
    """A reserva da Liberdade ficou velha e os investimentos sabem o valor de hoje."""
    reserve = PlanningRepository(ctx.db).reserve()
    if reserve is None or ctx.today - reserve[0] <= OLD:
        return
    items = InvestmentsModule().portfolio(ctx).investments
    total = sum(i.value_cents for i in items if i.kind is not InvestmentKind.pension)
    if total <= 0 or total == reserve[1]:
        return

    yield Offer(
        key="reserve",
        title=f"Sua reserva está com o valor de {reserve[0]:%d/%m}",
        detail=f"Era {format_brl(reserve[1])}. Seus investimentos, sem a previdência, somam hoje"
        f" {format_brl(total)}. Usar esse valor?",
        accept="Usar",
        commands=[_planning("atualizar_liberdade", reserve=f"{total / 100:.2f}")],
        undo=[_planning("desfazer_reserva", date=ctx.today.isoformat())],
        renews=30,
    )


SOURCES = [
    income_due,
    known_payment,
    new_statement,
    new_account_file,
    monthly,
    check_investments,
    training_backup,
    reserve_from_investments,
]
