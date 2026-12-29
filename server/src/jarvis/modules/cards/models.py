"""Formas de dados das faturas: o que veio no arquivo, a análise e os próximos meses."""

from datetime import date as Date
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from jarvis.modules.finance.models import Amount, Category, CategoryTotal, Month

MAX_FILE = 8_000_000  # bytes; uma planilha tem alguns kB, e um PDF pode ter as artes do banco


class ItemKind(StrEnum):
    purchase = "purchase"
    refund = "refund"  # estorno
    fee = "fee"  # multa, juros, IOF
    loan = "loan"  # dinheiro adiantado: limite convertido, Pix no crédito, saque
    aside = "aside"  # a pessoa disse que não é gasto dela
    previous = "previous"  # saldo da fatura anterior
    payment = "payment"


class CardItem(BaseModel):
    date: Date
    title: str  # como veio no arquivo
    merchant: str  # a chave que junta as compras no mesmo lugar
    name: str
    amount_cents: int  # negativo = estorno ou pagamento
    kind: ItemKind
    category: str
    installment: int | None = None
    installments: int | None = None


class CardPreview(BaseModel):
    """O que o arquivo tem, antes de gravar qualquer coisa."""

    card: str
    due_date: Date | None  # None = o arquivo não diz
    items: list[CardItem]
    spent_cents: int
    repeated: list[str]  # o que a pessoa já tinha lançado à mão
    skipped: list[str]  # linhas com valor que não deu para entender
    total_cents: int = 0  # a pagar: o gasto e o que mais a fatura cobra neste mês
    stated_cents: int | None = None  # o total escrito na fatura; None = o arquivo não diz
    account: bool = False  # é o extrato da conta: quem lê é o módulo de extrato


class StatementRef(BaseModel):
    id: int
    card: str
    due_date: Date
    spent_cents: int
    total_cents: int  # a pagar: a soma do arquivo, ou o valor que a pessoa corrigiu


class MerchantTotal(BaseModel):
    merchant: str
    name: str
    kind: ItemKind
    category: str
    count: int
    total_cents: int


class Statement(StatementRef):
    first_day: Date
    last_day: Date
    fees_cents: int  # dentro do gasto
    refunds_cents: int  # já descontado do gasto
    loan_cents: int  # fora do gasto, como os três seguintes
    aside_cents: int
    previous_cents: int
    paid_cents: int
    counted_cents: int  # a pagar, pela soma do arquivo
    pending_cents: int  # o que o arquivo diz que ficou do mês anterior; não está no total
    checked: bool  # o total foi comparado com o do banco
    clues: list[str]  # de onde pode vir a diferença entre o banco e o arquivo
    categories: list[CategoryTotal]
    merchants: list[MerchantTotal]


class UpcomingMonth(BaseModel):
    """PREVISÃO: só as parcelas que já existem. Compras novas entram por cima."""

    month: str  # do vencimento
    purchases_cents: int
    loan_cents: int
    total_cents: int
    count: int


class InstallmentPlan(BaseModel):
    name: str
    card: str
    amount_cents: int  # cada parcela
    installment: int
    installments: int
    remaining_cents: int
    last_month: str


class InsightGroup(StrEnum):
    attention = "attention"  # custa caro ou saiu do normal
    review = "review"  # talvez dê para viver sem


class Insight(BaseModel):
    group: InsightGroup
    title: str
    detail: str
    amount_cents: int


class CardsOverview(BaseModel):
    statements: list[StatementRef]  # da mais nova para a mais antiga
    current: Statement | None
    upcoming: list[UpcomingMonth]
    plans: list[InstallmentPlan]
    insights: list[Insight]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


CardName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=40),
    Field(title="Cartão"),
]
FileName = Annotated[str, Field(title="Nome do arquivo", max_length=300)]
Content = Annotated[
    str, Field(title="Arquivo em base64", min_length=1, max_length=MAX_FILE * 4 // 3 + 4)
]


IsCard = Annotated[
    bool, Field(title="É fatura", description="A pessoa disse que é fatura, mesmo sem parecer")
]


class ReadStatementArgs(_Args):
    name: FileName
    content: Content
    # Ajudam a ler datas sem ano; quando a pessoa já corrigiu na tela, valem mais que o arquivo.
    card: CardName | None = None
    due_date: Annotated[Date | None, Field(title="Vencimento")] = None
    is_card: IsCard = False


class ImportStatementArgs(_Args):
    name: FileName
    content: Content
    card: CardName
    due_date: Annotated[Date, Field(title="Vencimento")]
    remind: Annotated[bool, Field(title="Criar tarefa para pagar")] = False
    bank_total: Annotated[
        Amount | None, Field(title="Total no app do banco", description="Para conferir a leitura")
    ] = None
    is_card: IsCard = False


class CardsArgs(_Args):
    month: Month = None
    statement: Annotated[int | None, Field(title="Id da fatura", gt=0)] = None


class ClassifyArgs(_Args):
    merchant: Annotated[str, Field(title="Estabelecimento", min_length=1, max_length=200)]
    category: Annotated[
        Category | None, Field(title="Categoria", description="Vazio = não é gasto")
    ]


class StatementIdArgs(_Args):
    id: Annotated[int, Field(title="Id", gt=0)]


class StatementTotalArgs(StatementIdArgs):
    amount: Annotated[
        Amount | None,
        Field(title="Total a pagar", description="Como está no banco; null = a soma do arquivo"),
    ]


class StoredItem(CardItem):
    id: int
    statement_id: int
    transaction_id: int | None
    owned: bool


class StoredStatement(BaseModel):
    id: int
    card: str
    due_date: Date
    imported_at: datetime
    total_cents: int | None = None  # o do banco, quando é diferente da soma do arquivo
    checked: bool = False
