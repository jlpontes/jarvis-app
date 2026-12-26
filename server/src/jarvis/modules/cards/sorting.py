"""O que cada linha é, onde foi e em que categoria entra. Regras gerais; as correções da pessoa
valem mais que elas."""

import re

from jarvis.core.text import plain
from jarvis.modules.cards.models import CardItem, ItemKind
from jarvis.modules.cards.reader import Line
from jarvis.modules.finance.places import guess_category, merchant_of

FEES_CATEGORY = "juros e multas"

_FEE = re.compile(r"\b(multa|juros|iof|encargos?|rotativo)\b")
_LATE = re.compile(r"atras|\b(multa|juros|rotativo|mora)\b")
_PAYMENT = re.compile(r"\bpag(amento|to)\b")
_PREVIOUS = re.compile(
    r"\b(saldo|valor|fatura) (pendente|anterior|em atraso|restante|financiad[oa])|mes anterior"
)
_STILL_OWED = re.compile(r"pendente|em atraso|restante|financiad")
_LOAN = re.compile(
    r"limite convertido|convers\w+ (de |do )?limite|emprestimo|pix no credito|\bsaque\b"
    r"|parcelamento (de|da) fatura|fatura parcelada"
)
_DELIVERY = re.compile(r"^(ifd|ifood|rappi|zedelivery|ubereats|99food|aiqfome)")
_BACK = re.compile(
    r"^\W*(estorno|reembolso|devolu[çc][ãa]o)\b(\s+(de|da|do))?[\s:*-]*", re.IGNORECASE
)
type Learned = dict[str, tuple[ItemKind, str | None]]

# O que a pessoa pode trocar entre si; multa, estorno e pagamento são o que são.
CHOOSABLE = {ItemKind.purchase, ItemKind.loan, ItemKind.aside}
REFUNDABLE = CHOOSABLE | {ItemKind.refund}  # o estorno vai com o lugar: fora do gasto, ele também
SPENDING = {ItemKind.purchase, ItemKind.refund, ItemKind.fee}


def is_delivery(merchant: str) -> bool:
    return bool(_DELIVERY.match(merchant))


def is_late_fee(item: CardItem) -> bool:
    return item.kind is ItemKind.fee and bool(_LATE.search(plain(item.title)))


def is_still_owed(item: CardItem) -> bool:
    """Do mês anterior, já sem o que foi pago."""
    return bool(_STILL_OWED.search(plain(item.title)))


def _kind(line: Line) -> ItemKind:
    text = plain(line.raw_title)
    if line.cents < 0 and _PAYMENT.search(text):
        return ItemKind.payment
    if _PREVIOUS.search(text):
        return ItemKind.previous
    if line.cents < 0:
        return ItemKind.refund
    if _FEE.search(text):
        return ItemKind.fee
    return ItemKind.loan if _LOAN.search(text) else ItemKind.purchase


def sort_line(line: Line, learned: Learned) -> CardItem:
    kind = _kind(line)
    # "Estorno Loja Azul" vai com a "Loja Azul".
    title = _BACK.sub("", line.title) if kind is ItemKind.refund else line.title
    merchant, name = merchant_of(title or line.title)
    category = FEES_CATEGORY if kind is ItemKind.fee else guess_category(line.title, line.hint)
    if known := learned.get(merchant):
        if kind in CHOOSABLE or (kind is ItemKind.refund and known[0] is ItemKind.aside):
            kind = known[0]
        if kind is not ItemKind.fee and known[1]:
            category = known[1]
    # "Juros da conversão - 1/2" fala da parcela que atrasou, e não de juros a vir.
    pair = line.installment if kind in CHOOSABLE else None
    return CardItem(
        date=line.date,
        title=line.raw_title,
        merchant=merchant,
        name=name,
        amount_cents=line.cents,
        kind=kind,
        category=category,
        installment=pair[0] if pair else None,
        installments=pair[1] if pair else None,
    )
