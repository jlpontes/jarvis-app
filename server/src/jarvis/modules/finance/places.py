"""O lugar de um gasto: o nome limpo, a categoria provável e se parece assinatura.

Regras gerais, sem IA. O que a pessoa já corrigiu vale mais que elas.
"""

import re

from jarvis.core.text import plain
from jarvis.modules.finance.models import DEFAULT_CATEGORY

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
                    r"|sorvet|acai|doceria|almoco|jantar\b|\bjanta\b|comida|marmita"
                    r"|chocolat|confeit|mc ?donald|starbucks|food|grill"
                    r"|gastronom|vending|kopenhagen|cacau show"),
    ("mercado", r"mercad(?!o ?(pago|livre))|market|carrefour|atacad|assai|hortifrut|sacolao"
                r"|acougue|pao de acucar|mercearia|mini ?extra"),
    ("transporte", r"\buber|gasolina|\b99\b"
                   r"|99app|99 ?pop|taxi|\bposto|auto ?posto|combustiv|shell|ipiranga"
                   r"|petrobras|estaciona|parking|pedagio|sem ?parar|veloe|metro\b|cptm|\bonibus"
                   r"|passagem|passagens|latam|\bgol\b|azul linhas|localiza"),
    ("contas", r"\bvivo\b|\bclaro\b|\btim\b|\boi\b|internet|telefon|energia|enel|cpfl|sabesp"
               r"|conta de (luz|agua|gas)\b|saneamento|eletropaulo|neoenergia|equatorial"
               r"|energisa|cemig|copel\b|celesc|coelba|comgas|copasa|sanepar"
               r"|anuidade|seguro|tarifa"),
    ("educação", r"livrari|editora|curso|udemy|alura|coursera|faculdade|universidade|escola"
                 r"|papelaria|kindle|educacao"),
    ("lazer", r"steam|playstation|xbox|nintendo|\bpsn\b|netflix|spotify|disney|hbo|globoplay"
              r"|youtube|deezer|crunchyroll|cinema|cinemark|ingresso|teatro|show|jogos|games?\b"
              r"|figurinhas|\bcards\b|lazer|entretenimento|hotel|airbnb|booking"),
    ("compras", r"amazon|mercado ?livre|mercadolivre|magalu|magazine|shopee|shein|aliexpress"
                r"|renner|riachuelo|zara|centauro|decathlon|netshoes|perfum|boticario|natura"
                r"|\bstore\b|loja|joia|vestuario|calcados|cosmetic"),
    ("moradia", r"aluguel|condominio|imobiliaria|\biptu\b|leroy|tok ?stok|\bmoveis\b|construc"),
]  # fmt: skip
_RULES = [(category, re.compile(pattern)) for category, pattern in _CATEGORIES]

# "Pag*Loja", "Mp *Loja": quem cobra é a maquininha; quem vendeu vem depois.
_MIDDLEMAN = re.compile(r"^(pag|pg|mp|mercadopago|ec|dl|ebn|sumup|picpay|paypal|htm)\s*\*\s*", re.I)


def merchant_of(title: str) -> tuple[str, str]:
    """(chave, nome). "Fs Home Market" e "FSHOMEMARKETLTDA" são o mesmo lugar."""
    name = _MIDDLEMAN.sub("", title).strip(" -*") or title
    key = re.sub(r"[^a-z0-9]", "", plain(name))
    if re.match(r"ifd|ifood", key):
        return "ifood", "iFood"
    key = re.sub(r"(ltda|eireli|sa)$", "", key) if len(key) > 8 else key
    key = re.sub(r"(?<=[a-z]{4})\d+$", "", key)  # o número da filial
    return key or plain(name), name


def is_subscription(title: str) -> bool:
    return bool(_SUBSCRIPTION.search(plain(title)))


def guess_category(*texts: str) -> str:
    for text in map(plain, texts):
        for category, pattern in _RULES:
            if text and pattern.search(text):
                return category
    return DEFAULT_CATEGORY


_PART = re.compile(r"\s*\(\d+/\d+\)$")


def is_installment(description: str) -> bool:
    return bool(_PART.search(description))


def place_key(description: str) -> str:
    """A chave que junta "Netflix", "NETFLIX.COM" e "Netflix (2/3)" quando são o mesmo texto."""
    return merchant_of(_PART.sub("", description))[0]


def resembles(one: str, other: str) -> bool:
    """Um nome dentro do outro: "Netflix" e "NETFLIX.COM", "Luz" e "Luz Enel"."""
    short, long = sorted((place_key(one), place_key(other)), key=len)
    if len(short) >= 4 and short in long:
        return True
    words, others = set(plain(one).split()), set(plain(other).split())
    return bool(words and others) and (words <= others or others <= words)
