"""O que cada linha é, onde foi e em que categoria entra. Regras gerais; as correções da pessoa
valem mais que elas."""

import re

from jarvis.core.text import plain
from jarvis.modules.cards.models import CardItem, ItemKind
from jarvis.modules.cards.reader import Line
from jarvis.modules.finance.models import DEFAULT_CATEGORY

FEES_CATEGORY = "juros e multas"

_FEE = re.compile(r"\b(multa|juros|iof|encargos?|rotativo)\b")
_LATE = re.compile(r"atras|\b(multa|juros|rotativo|mora)\b")
_PAYMENT = re.compile(r"\bpag(amento|to)\b")
_PREVIOUS = re.compile(
    r"\b(saldo|valor|fatura) (pendente|anterior|em atraso|restante|financiad[oa])|mes anterior"
)
_LOAN = re.compile(
    r"limite convertido|convers\w+ (de |do )?limite|emprestimo|pix no credito|\bsaque\b"
    r"|parcelamento (de|da) fatura|fatura parcelada"
)
_DELIVERY = re.compile(r"^(ifd|ifood|rappi|zedelivery|ubereats|99food|aiqfome)")
_SUBSCRIPTION = re.compile(
    r"netflix|spotify|disney|hbo|\bmax\b|prime video|amazon ?prime|globoplay|youtube|deezer"
    r"|crunchyroll|paramount|apple\.?com|icloud|google (one|storage)|openai|chatgpt|claude"
    r"|github|notion|canva|adobe|microsoft|dropbox|wellhub|gympass|totalpass|playstation ?plus"
    r"|game ?pass|assinatura|mensalidade"
)

# A primeira que casar vence: do mais específico para o mais geral.
_CATEGORIES = [
    ("saúde", r"farmacia|drogari|drogasil|droga ?raia|pague ?menos|wellhub|gympass|totalpass"
              r"|academia|clinica|hospital|laborator|odonto|dentista|medic|psicolog|saude|otica"),
    ("alimentação", r"\bifd|ifood|rappi|uber ?eats|zedelivery|ze delivery|aiqfome|restaurant"
                    r"|lanch|padaria|panific|pizz|burg|sushi|cafe|coffee|bar\b|bares|churrasc"
                    r"|sorvet|acai|doceria|chocolat|confeit|mc ?donald|starbucks|food|grill"
                    r"|gastronom|vending|kopenhagen|cacau show"),
    ("mercado", r"mercad(?!o ?(pago|livre))|market|carrefour|atacad|assai|hortifrut|sacolao"
                r"|acougue|pao de acucar|mercearia|mini ?extra"),
    ("transporte", r"\buber|\b99\b|99app|99 ?pop|taxi|\bposto|auto ?posto|combustiv|shell|ipiranga"
                   r"|petrobras|estaciona|parking|pedagio|sem ?parar|veloe|metro\b|cptm|\bonibus"
                   r"|passagem|passagens|latam|\bgol\b|azul linhas|localiza"),
    ("contas", r"\bvivo\b|\bclaro\b|\btim\b|\boi\b|internet|telefon|energia|enel|cpfl|sabesp"
               r"|anuidade|seguro|tarifa"),
    ("educação", r"livrari|editora|curso|udemy|alura|coursera|faculdade|universidade|escola"
                 r"|papelaria|kindle|educacao"),
    ("lazer", r"steam|playstation|xbox|nintendo|\bpsn\b|netflix|spotify|disney|hbo|globoplay"
              r"|youtube|deezer|crunchyroll|cinema|cinemark|ingresso|teatro|show|jogos|games?\b"
              r"|figurinhas|\bcards\b|lazer|entretenimento|hotel|airbnb|booking"),
    ("compras", r"amazon|mercado ?livre|mercadolivre|magalu|magazine|shopee|shein|aliexpress"
                r"|renner|riachuelo|zara|centauro|decathlon|netshoes|perfum|boticario|natura"
                r"|\bstore\b|loja|joia|vestuario|calcados|cosmetic"),
    ("moradia", r"aluguel|condominio|leroy|tok ?stok|\bmoveis\b|construc"),
]  # fmt: skip
_RULES = [(category, re.compile(pattern)) for category, pattern in _CATEGORIES]

# "Pag*Loja", "Mp *Loja": quem cobra é a maquininha; quem vendeu vem depois.
_MIDDLEMAN = re.compile(r"^(pag|pg|mp|mercadopago|ec|dl|ebn|sumup|picpay|paypal|htm)\s*\*\s*", re.I)

type Learned = dict[str, tuple[ItemKind, str]]

# O que a pessoa pode trocar entre si; multa, estorno e pagamento são o que são.
CHOOSABLE = {ItemKind.purchase, ItemKind.loan, ItemKind.aside}
SPENDING = {ItemKind.purchase, ItemKind.refund, ItemKind.fee}


def merchant_of(title: str) -> tuple[str, str]:
    """(chave, nome). "Fs Home Market" e "FSHOMEMARKETLTDA" são o mesmo lugar."""
    name = _MIDDLEMAN.sub("", title).strip(" -*") or title
    key = re.sub(r"[^a-z0-9]", "", plain(name))
    if re.match(r"ifd|ifood", key):
        return "ifood", "iFood"
    key = re.sub(r"(ltda|eireli|sa)$", "", key) if len(key) > 8 else key
    key = re.sub(r"(?<=[a-z]{4})\d+$", "", key)  # o número da filial
    return key or plain(name), name


def is_delivery(merchant: str) -> bool:
    return bool(_DELIVERY.match(merchant))


def is_subscription(title: str) -> bool:
    return bool(_SUBSCRIPTION.search(plain(title)))


def is_late_fee(item: CardItem) -> bool:
    return item.kind is ItemKind.fee and bool(_LATE.search(plain(item.title)))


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


def _guess(*texts: str) -> str:
    for text in map(plain, texts):
        for category, pattern in _RULES:
            if text and pattern.search(text):
                return category
    return DEFAULT_CATEGORY


def sort_line(line: Line, learned: Learned) -> CardItem:
    kind = _kind(line)
    merchant, name = merchant_of(line.title)
    category = FEES_CATEGORY if kind is ItemKind.fee else _guess(line.title, line.hint)
    if known := learned.get(merchant):
        if kind in CHOOSABLE:
            kind = known[0]
        if kind is not ItemKind.fee and known[1] != DEFAULT_CATEGORY:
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
