"""O que cada linha do extrato é e com quem foi. As correções da pessoa valem mais que as regras."""

import re

from jarvis.core.text import plain
from jarvis.modules.accounts.models import LineKind
from jarvis.modules.finance.places import guess_category

_YIELD = re.compile(
    r"^rend(imentos?)?$|\b(rend(imentos?)?|juros) (pago|sobre|da? conta|de aplic|poup|liquido)"
)
_CARD = re.compile(
    r"\b(pag(amento|to)?|pgto|gastos?|debito|deb|liquidacao)\b.{0,24}"
    r"(\bcartao (de )?cred(ito)?\b|\bitaucard\b|\bfat(ura)? (de |do )?cartao\b)"
    r"|\bfatura (de |do )?cartao\b"
)
_BILL = re.compile(r"\bfat(ura)?\b(?P<whose>.*)$")
# "Fatura Vivo" é uma conta de verdade. A Porto Seguro também tem cartão.
_HOME = {"contas", "educação", "moradia", "saúde"}
_INSURER = re.compile(r"\bporto seguro\b")
_FEE = re.compile(r"\b(anuidade|tarifa|iof|juros|seguro|multa)\b")
_GENERIC = re.compile(
    r"\b(pix|transf(erencia)?|ted|doc|tef|envi(ad[oa]|o)|recebid[oa]|recebimento|pag(amento|to)?|pgto"
    r"|boleto|compra|debito|deb|credito|cred|qrs?|code|para|de|do|da|no|na|em|pelo|via|cartao|conta"
    r"|titulos?|efetuad[oa]|autom(atico)?|deposito|saque|estorno|int)\b|[\W\d_]"
)
_SAVED = re.compile(
    r"\b(aplicacao|aplic|resgate|resg|rdb|cdb|lci|lca|poupanca|caixinhas?|cofrinho|tesouro direto"
    r"|dinheiro (guardado|retirado))\b"
)
_OWN = re.compile(r"mesma titularidade|entre (minhas )?contas|conta propria|contas proprias")
_BACK = re.compile(r"\b(estorno|reembolso|devolucao|devolvid[oa])\b")
_SALARY = re.compile(
    r"\b(salario|folha|proventos|remuneracao|vencimentos|13[oº]|decimo terceiro)\b"
)

# "Transferência enviada pelo Pix - Fulano - •••.123", "PIX TRANSF FULANO 12/12", "Pix para Fulano"
_PIX = re.compile(
    r"^(?:transfer[êe]ncia|transf\.?|pix(?:\s*-\s*(?:enviad|recebid)[oa])?|ted|doc|tef)\b.*?"
    r"(?:\s*[-:]\s+|:\s*|\b(?:para|de)\s+|\b(?:transf|qrs|qr code|enviad[oa]|recebid[oa])\s+)"
    r"(?!pelo\b|pix\b|via\b|para\b|de\b)(?P<who>.+)$",
    re.IGNORECASE,
)
_SHOP = re.compile(
    r"^(?:compra|pagamento|pagto|pgto|d[ée]bito)\b(?:\s+(?:no|na|com|de|em|via|efetuad[oa]|boleto"
    r"|cart[ãa]o|d[ée]bito|conta|t[íi]tulo|nupay|autom[áa]tico))*\s*[-:]\s*(?P<who>.+)$",
    re.IGNORECASE,
)
_BACK_START = re.compile(
    r"^(?:estorno|reembolso|devolu[çc][ãa]o)\b(?:\s+(?:de|do|da|recebid[oa]|pelo|pix))*\s*[-:]?\s*",
    re.IGNORECASE,
)
_NOISE = re.compile(
    r"^\d{2}/\d{2}(/\d{2,4})?(\s+\d{2}:\d{2})?\s+|\s+\d{2}/\d{2}(/\d{2,4})?$"
    r"|^cp\s*:?\s*\d+\s*-?\s*|^no estabelecimento\s+|^\d{6,}\s*-?\s*",
    re.IGNORECASE,
)


def kind_of(title: str) -> LineKind:
    text = plain(title)
    if _YIELD.search(text):
        return LineKind.counts
    if _pays_card(text) and not _BACK.search(text):
        return LineKind.card
    if _OWN.search(text):
        return LineKind.own
    return LineKind.saved if _SAVED.search(text) else LineKind.counts


def _pays_card(text: str) -> bool:
    if _FEE.search(_INSURER.sub("", text)):
        return False
    if _CARD.search(text):
        return True
    bill = _BILL.search(text)
    # Quase toda fatura é de cartão, de banco ou de loja. As outras são contas da casa.
    return bill is not None and guess_category(_INSURER.sub("", bill["whose"])) not in _HOME


def says_who(description: str) -> bool:
    """ "Pix enviado" serve para muita gente: uma escolha feita nele não vale para o próximo."""
    return bool(_GENERIC.sub("", plain(description)))


def is_salary(title: str) -> bool:
    return bool(_SALARY.search(plain(title)))


def is_yield(title: str) -> bool:
    return bool(_YIELD.search(plain(title)))


def _name(text: str) -> str:
    """ "MARIA DA SILVA - •••.123.456-•• - BANCO X" → "Maria da Silva"."""
    text = text.split(" - ")[0].strip(" \"'“”")
    for _ in range(2):
        text = _NOISE.sub("", text).strip(" \"'“”-")
    if text.isupper():
        small = {"Da", "De", "Do", "Das", "Dos", "E"}
        text = " ".join(w.lower() if w in small else w for w in text.title().split())
    return text


def describe(title: str, cents: int) -> str:
    """O nome que a pessoa reconhece em Finanças."""
    back = cents > 0 and _BACK.search(plain(title))
    if back:
        title = _BACK_START.sub("", title) or title
    if (match := _PIX.match(title)) and (who := _name(match["who"])):
        text = who if back else f"Pix {'de' if cents > 0 else 'para'} {who}"
        if not back and not re.search(r"\bpix\b", plain(title)):
            text = f"Transferência {'de' if cents > 0 else 'para'} {who}"
    elif match := _SHOP.match(title):
        text = _name(match["who"]) or title
    else:
        text = title if " - " in title and not back else _name(title) or title
    text = f"Estorno: {text}" if back else text
    return (text[:1].upper() + text[1:])[:200]
