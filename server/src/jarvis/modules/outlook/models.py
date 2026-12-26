"""Formas de dados da previsão. Tudo aqui é PREVISTO: nada foi gasto nem gravado."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from jarvis.modules.finance.models import Amount


class Verdict(StrEnum):
    fits = "fits"
    tight = "tight"  # cabe, mas quase não sobra nada
    short = "short"  # em algum mês falta dinheiro
    unknown = "unknown"  # falta saber quanto entra


class MonthLeft(BaseModel):
    """Um mês previsto: o que entra, o que sai e o que sobra."""

    month: str
    income_cents: int  # o que já entrou e o que deve entrar
    bills_cents: int  # contas fixas, pagas ou não
    spent_cents: int  # gastos do dia a dia que já aconteceram
    usual_cents: int  # o que ainda costuma sair no dia a dia
    installments_cents: int  # parcelas já assumidas que ainda não foram lançadas
    left_cents: int
    purchase_cents: int  # a parte da compra que cai neste mês
    after_cents: int  # o que sobra com a compra


class Outlook(BaseModel):
    months: list[MonthLeft]
    income_known: bool
    income_guessed: bool  # sem receita fixa cadastrada: veio do que costuma entrar
    usual_months: int  # quantos meses completos entraram na média; 0 = sem histórico
    notes: list[str]  # o que foi suposto, para a pessoa saber
    daily_cents: int | None  # quanto dá para gastar por dia até o fim do mês, sem a compra
    price_cents: int | None
    installments: int
    verdict: Verdict | None  # None = ninguém perguntou de uma compra
    saved_by: str | None  # o mês em que as sobras somadas pagam a compra à vista
    split_in: int | None  # o menor número de parcelas que cabe em todos os meses
    reserve_percent: int | None  # quanto a compra levaria da reserva


class OutlookArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price: Annotated[
        Amount | None,
        Field(title="Preço", description="Preço TOTAL da compra; vazio = só ver quanto sobra"),
    ] = None
    installments: Annotated[
        int, Field(title="Parcelas", description="1 = à vista", ge=1, le=24)
    ] = 1
