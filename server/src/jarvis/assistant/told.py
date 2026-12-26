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
    "treino": ("trein", "malh", "academia"),
    "leitura": ("li", "lendo", "ler", "livro", "pagina"),
    "estudo": ("estud",),
    "suplemento": ("tomei", "tomar", "creatina", "whey", "vitamina"),
    "cardio": ("corri", "correr", "corrida", "esteira", "bike"),
}

# "Esqueci de marcar que treinei" e "quero registrar 30 minutos": o que faltou foi só anotar.
_NOTE = r"(?:marq|marc|anot|avis|registr|fal|diz|diss|cont|coloc|lanc|dar baixa)"
_TO_NOTE = re.compile(
    rf"\b(?:esqueci de|nao|vou|quero|queria|preciso|falta|preciso que voce) (?:te )?{_NOTE}\w*"
    rf"|\be?me (?:lembra|avisa) que (?={_NOTE})"
)
_COMMAND = re.compile(r"\b(marca|marque|registra|registre|anota|anote|lanca|lance|baixa|pode)\b")
_NOT = re.compile(r"\b(nao|nem|nunca|pulei|faltei|deixei de|esqueci)\b")
_LATER = re.compile(
    r"\b(vou|vamos|vai|irei|pretendo|quero|queria|preciso|falta|faltam|tenho (?:que|de)"
    r"|me (?:lembr|avis)\w+|pago (?:a|o|as|os|isso))\b"
)
_AHEAD = re.compile(r"\b(amanha|semana que vem|mes que vem|mais tarde|daqui a pouco)\b")
# Terminações de verbo no passado, menos as palavras comuns que acabam igual.
_DID = re.compile(
    r"\b(?!(?:aqui|ali|dai|vai|pai|sai|vou|sou|dou|tou|estou|sabado|mercado|feriado|cansad[oa]"
    r"|ocupad[oa]|atrasad[oa]|comida|vida|estado|lado|cuidado|agenda)\b)"
    r"(?:[a-z]{2,}(?:ei|i|ou|iu|eu|[ai]d[oa]s?)|li|fiz|feit[oa]s?|pag[oa]s?|ok)\b"
)
_CUT = re.compile(r"[,.;:!\n]| mas | porem | so que | e | porque | pois |(?<=\?)")
# "Treinei agora vou dormir", sem vírgula, é como a voz entrega.
_TURN = re.compile(r" (?=(?:nao|nem|vou|falta|preciso)\b)")


def _names(subject: str) -> list[str]:
    """Os começos de palavra que falam do assunto: "Luz Enel" → luz, enel."""
    words = [w for w in re.findall(r"[a-z]{3,}", plain(subject)) if w not in ("conta", "plano")]
    more = [
        also
        for word in words
        for key, group in _ALSO.items()
        if word.startswith(key)
        for also in group
    ]
    return [w[:-1] if len(w) > 4 and w[-1] in "aos" else w for w in words] + more


def _mentions(part: str, names: list[str]) -> bool:
    return any(re.search(rf"\b{name}{'' if len(name) > 3 else r'\b'}", part) for name in names)


def _parts(text: str) -> list[str]:
    parts: list[str] = []
    for whole in _CUT.split(text):
        open_ = ""
        for piece in _TURN.split(whole):
            open_ = f"{open_} {piece}".strip()
            if _DID.search(open_):  # "a luz não foi paga" só termina em "paga"
                parts.append(open_)
                open_ = ""
        parts.append(open_)
    return [part for part in parts if part]


def told(said: str, subject: str) -> Told:
    names = _names(subject)
    clear = after = False  # um pedaço que diz que não, ou que vai ser; e um que diz que foi
    about: list[bool] = []
    for part in _parts(_TO_NOTE.sub(" marca ", plain(said))):
        did = bool(_DID.search(part) or _COMMAND.search(part))
        without = any(re.search(rf"\bsem (?:\w+ )?{name}", part) for name in names)
        later = _LATER.search(part) or (_AHEAD.search(part) and not did)
        asks = "?" in part and not _COMMAND.search(part)
        denied = bool(_NOT.search(part) or without or later or asks)
        clear = clear or denied
        after = after or (did and not denied)
        if _mentions(part, names) and (denied or did):
            about.append(not denied)
    if about:
        return Told.yes if any(about) else Told.no
    if not clear:
        return Told.yes
    return Told.unclear if after else Told.no
