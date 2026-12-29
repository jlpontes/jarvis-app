"""O que é um PDF, pelas palavras que só aquele tipo de documento usa."""

import re

from jarvis.core.pdf import rows_of, text_of
from jarvis.core.text import plain
from jarvis.modules.inbox.models import DocumentKind

_FEW = 40  # com menos letras que isso, o PDF é uma foto
_WORDS: list[tuple[DocumentKind, str]] = [  # cada expressão diferente vale um ponto
    (
        DocumentKind.payslip,
        r"holerite|contra\W?cheque|(recibo|demonstrativo) de pagamento( de salario)?|folha mensal"
        r"|\bproventos\b|\bvencimentos\b|\bfgts\b|f\.g\.t\.s|\birrf\b|salario (base|contratual)"
        r"|liquido a receber|valor liquido",
    ),
    (
        DocumentKind.card,
        r"\bfatura\b|pagamento minimo|limite (total|de credito|disponivel)|melhor dia de compra"
        r"|rotativo|total a pagar|\bparcela \d|encargos|cartao de credito|\bcartoes\b",
    ),
    (
        DocumentKind.account,
        r"\bextrato\b|saldo (anterior|do dia|final|inicial|em conta)|conta corrente"
        r"|\bsaldo\b|movimentacoes da conta",
    ),
    (
        DocumentKind.receipt,
        r"comprovante|\bpix\b|recibo\b|nota fiscal|cupom|\bnf\W?e\b|\bdanfe\b|id da transacao"
        r"|autenticacao|favorecido|pagador",
    ),
]


def kind_of(data: bytes) -> DocumentKind:
    text = plain(text_of(rows_of(data)))
    if len(re.sub(r"\W", "", text)) < _FEW:
        return DocumentKind.scan
    points = {kind: len({m[0] for m in re.finditer(words, text)}) for kind, words in _WORDS}
    best = max(points, key=lambda kind: points[kind])  # no empate, a ordem da lista
    return best if points[best] >= 2 else DocumentKind.receipt
