"""O que a pessoa contou de um hábito ou de uma conta: aconteceu, não, ou não dá para saber.

"Não treinei, acordei tarde" tem um verbo no passado, e mesmo assim não houve treino. Por isso a
frase é lida em pedaços, e vale o pedaço que fala do assunto.
"""

import re
from enum import StrEnum

from jarvis.core.text import plain


class Told(StrEnum):
    yes = "yes"
    no = "no"
    unclear = "unclear"  # quem decide é a pessoa, no cartão


# Como se fala de um hábito sem dizer o nome dele.
_ALSO = {
    "academia": ("trein", "malh", "muscul"),
    "muscula": ("trein", "malh", "academia"),
    "treino": ("trein", "malh", "academia"),
    "leitura": ("li", "lendo", "ler", "livro", "pagina"),
    "ler": ("li", "lendo", "leitura", "livro", "pagina"),
    "estud": ("estud",),
    "suplemento": ("tomei", "tomar", "creatina", "whey", "vitamina"),
    "esporte": ("jogu", "jogar", "futebol", "volei", "tenis", "padel", "natacao", "nadei"),
    "cardio": (
        *("corri", "correr", "corrida", "esteira", "bike", "pedal", "bicicleta", "eliptico"),
        "caminh",
    ),
    "corr": ("corri", "correr", "corrida", "esteira"),
    "medit": ("medit",),
    "nata": ("nadei", "nadar", "natacao"),
    "nada": ("nadei", "nadar", "natacao"),
    "caminha": ("caminh",),
    "along": ("along",),
    "yoga": ("ioga",),
    "ioga": ("yoga",),
    "agua": ("bebi", "beber"),
}

# "Esqueci de marcar que treinei" e "quero registrar 30 minutos": o que faltou foi só anotar.
_NOTE = r"(?:marq|marc|anot|avis|registr|fal|diz|diss|cont|coloc|lanc|dar baixa)"
_TO_NOTE = re.compile(
    rf"\b(?:esqueci de|nao|vou|quero|queria|preciso|falta|preciso que voce) (?:te )?{_NOTE}\w*"
    rf"|\be?me (?:lembra|avisa) que (?={_NOTE})"
)
_COMMAND = re.compile(r"\b(marca|marque|registra|registre|anota|anote|lanca|lance|baixa|pode)\b")
_NOT = re.compile(
    r"\b(nao|nem|nunca|pulei|faltei|furei|matei|perdi|tentei|deixei de|esqueci"
    r"|fechad[oa]|fechou|cancelei)\b"
)
_LATER = re.compile(
    r"\b(vou|vamos|vai|irei|ia|iam|iria|indo|devia|deveria|era pra"
    r"|pretendo|quero|queria|preciso|falta|faltam|tenho (?:que|de)"
    r"|me (?:lembr|avis)\w+|pago (?:a|o|as|os|isso))\b"
)
_AHEAD = re.compile(r"\b(amanha|semana que vem|mes que vem|mais tarde|daqui a pouco)\b")
# Terminações de verbo no passado, menos as palavras comuns que acabam igual.
_DID = re.compile(
    r"\b(?!(?:aqui|daqui|ali|dai|vai|pai|sai|vou|sou|dou|tou|estou|sabado|mercado|feriado|cansad[oa]"
    r"|ocupad[oa]|atrasad[oa]|comida|vida|estado|lado|cuidado|agenda)\b)"
    r"(?:[a-z]{2,}(?:ei|i|ou|iu|eu|[ai]d[oa]s?)|li|fiz|deu|feit[oa]s?|pag[oa]s?|ok)\b"
)
_EVERYTHING = re.compile(r"\b(?:tudo|todos|rotina|habitos)\b")
# "Quase paguei", "acho que paguei", "meu irmão treinou": quem sabe é a pessoa.
_MAYBE = re.compile(
    r"\b(?:quase|acho que|sera que|ve se|veja se|talvez|nao (?:sei|lembro) se)\b"
    r"|\b(?:meu|minha|o|a) (?:irmao|irma|pai|mae|amig[oa]|namorad[oa]|espos[oa]|marido|filh[oa]"
    r"|prim[oa]|colega) (?:\w+ ){0,2}?\w+(?:ou|eu|iu)\b"
)
# "Não furei a dieta" é ter feito.
_KEPT_IT = re.compile(r"\bnao (?:furei|sai d[aeo]|quebrei|falhei|pulei|faltei)\b")
_MONEY = re.compile(r"\b(?:pag(?:uei|ar|o)|gastei|custou|mensalidade)\b")
_CUT = re.compile(r"[,.;:!\n]| mas | porem | so que | e | porque | pois |(?<=\?)")
# "Treinei agora vou dormir", sem vírgula, é como a voz entrega.
_TURN = re.compile(
    r" (?=(?:nao|nem|vou|falta|preciso|so|ontem|hoje|fiquei|me (?:lembr|avis)\w+)\b)"
)


def _names(subject: str) -> list[str]:
    """Os começos de palavra que falam do assunto: "Luz Enel" → luz, enel."""
    skip = ("conta", "plano", "nao", "sem")
    words = [w for w in re.findall(r"[a-z]{3,}", plain(subject)) if w not in skip]
    more = [
        also for w in words for key, group in _ALSO.items() if w.startswith(key) for also in group
    ]
    # "Fumar" também é "fumei"; "beber", "bebi".
    more += [w[:-2] + end for w in words if w[-2:] in ("ar", "er", "ir") for end in ("ei", "i")]
    return [w[:-1] if len(w) > 4 and w[-1] in "aos" else w for w in words] + more


def mentions(said: str, subject: str) -> bool:
    """A pessoa falou disto? "Corri 5 km" não é a academia; "fiz tudo hoje" é cada hábito."""
    names, text = _names(subject), plain(said)
    return not names or _mentions(text, names) or bool(_EVERYTHING.search(text))


def _mentions(part: str, names: list[str]) -> bool:
    return any(re.search(rf"\b{name}{'' if len(name) > 3 else r'\b'}", part) for name in names)


def _parts(text: str) -> list[str]:
    parts: list[str] = []
    for whole in _CUT.split(text):
        open_ = ""
        for piece in _TURN.split(whole):
            open_ = f"{open_} {piece}".strip()
            if whole.endswith("?") and not open_.endswith("?"):  # "treinei hoje?" pergunta tudo
                open_ += "?"
            if _DID.search(open_):  # "a luz não foi paga" só termina em "paga"
                parts.append(open_)
                open_ = ""
        parts.append(open_)
    return [part for part in parts if part]


def told(said: str, subject: str, *, money: bool = False) -> Told:
    """`money`: o assunto é uma conta, e "paguei" fala dela; num hábito, "paguei a academia" não."""
    names, text = _names(subject), _TO_NOTE.sub(" marca ", plain(said))
    if re.match(r"(?:sem|nao)\b", plain(subject)):  # o hábito é não fazer: "Não fumar"
        return Told.yes if _NOT.search(text) or re.search(r"\bsem\b", text) else Told.unclear
    text = _KEPT_IT.sub("fiz", text)
    for name in names:  # "fiz tudo menos a academia"
        if re.search(rf"\b(?:menos|exceto|tirando|so falt\w+|faltou)(?: \w+)? {name}", text):
            return Told.no
    clear = after = False  # um pedaço que diz que não, ou que vai ser; e um que diz que foi
    about: list[bool] = []
    for part in _parts(text):
        did = bool(_DID.search(part) or _COMMAND.search(part) or re.search(r"\d", part))
        if not money and _MONEY.search(part):
            continue
        without = any(re.search(rf"\bsem (?:\w+ )?{name}", part) for name in names)
        later = _LATER.search(part) or (_AHEAD.search(part) and not did)
        asks = "?" in part and not _COMMAND.search(part)
        denied = bool(_NOT.search(part) or without or later or asks)
        clear = clear or denied
        after = after or (did and not denied)
        if _mentions(part, names) and (denied or did):
            about.append(not denied)
    if about:
        known = Told.yes if about[-1] else Told.unclear if any(about) else Told.no
    elif clear:
        known = Told.unclear if after else Told.no
    else:
        known = Told.yes if after else Told.unclear
    if known is Told.no and re.search(r"\bsim\b", text):  # "hoje não treinei, ontem sim"
        return Told.unclear
    return Told.unclear if known is Told.yes and _MAYBE.search(text) else known
