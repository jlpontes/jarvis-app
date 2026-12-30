"""Prova de um modelo de IA local com frases do dia a dia, num banco temporário.

    uv run python scripts/eval_assistant.py gemma4:26b [trecho da frase]

Compara o que MUDOU no banco e nas propostas, não o texto da resposta.
Data fixa: sexta-feira, 25/12/2026, às 19h em São Paulo.
"""

import base64
import contextlib
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar
from zoneinfo import ZoneInfo

from jarvis.assistant.embed import OllamaEmbedder
from jarvis.assistant.llm import OllamaModel
from jarvis.assistant.models import ProposalStatus, Turn
from jarvis.assistant.service import Assistant
from jarvis.assistant.store import ConversationStore
from jarvis.core.command import Command
from jarvis.core.database import Database
from jarvis.core.embedder import Vector
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.modules import build_registry
from jarvis.modules.investments.repository import InvestmentRepository
from jarvis.modules.search.module import SearchModule

NOW = datetime(2026, 12, 25, 22, 0, tzinfo=UTC)
TZ = ZoneInfo("America/Sao_Paulo")

# Em novembro, para não mexer nas contas de dezembro das outras frases.
STATEMENT = """date,title,amount
2026-11-28,Loja Azul - Parcela 1/3,70
2026-11-28,Curso Lua - Parcela 2/6,150
2026-11-27,Ifd*Cantina Boa,60
2026-11-26,Ifd*Pizza Sol,50
2026-11-26,Multa por fatura atrasada,18.40
2026-11-26,Pix no Crédito,100
"""


BEFORE = {"CDB Azul": (100000, 100000), "Previdência": (500000, 500000)}


@dataclass
class World:
    """O estado depois da conversa."""

    tasks: list[Any]  # só as novas
    money: list[Any]  # só os novos
    turns: list[Turn]
    habits: dict[str, int]  # quantidade registrada em cada dia: "Estudo 2026-12-25" → 40
    modes: dict[str, str]  # modo de 25/12 a 03/01
    diary: str | None  # a nota de hoje
    events: list[Any]  # compromissos novos
    learned: list[Any]  # anotações novas do diário de aprendizado
    invested: dict[str, tuple[int, int]]  # "CDB Azul" → (saldo real, quanto a pessoa pôs)
    withdrew: int  # centavos
    facts: list[str]  # o que foi para a memória nesta conversa
    birthdays: list[str]  # "Aniversário da mãe 03-12", os novos que voltam todo ano
    absences: list[tuple[str, str]]  # ("Inglês", "2026-12-21")
    bills: dict[str, tuple[int, int, bool]]  # "Internet" → (centavos, dia, paga)
    goals: list[Any]  # metas criadas na conversa
    focus: tuple[str, int, bool] | None  # (assunto, minutos, conta num hábito)
    broken: list[str] = field(default_factory=list[str])  # cartões que deram erro ao aprovar
    reply: str = field(init=False)
    proposals: list[tuple[str, str]] = field(init=False)

    def __post_init__(self) -> None:
        self.reply = self.turns[-1].reply.lower()
        self.proposals = [
            (f"{p.module}.{p.action}", f"{p.target} {p.changes}")
            for t in self.turns
            for p in t.proposals
        ]

    @property
    def used(self) -> set[str]:
        return {f"{a.module}.{a.action}" for t in self.turns for a in t.actions}

    @property
    def quiet(self) -> bool:
        return not (
            self.tasks
            or self.money
            or self.proposals
            or self.habits
            or self.changed_modes
            or self.diary
            or self.learned
            or self.events
            or self.absences
            or self.facts
            or self.birthdays
            or self.focus
            or self.goals
            or self.invested != BEFORE
        )

    @property
    def lost(self) -> bool:
        """Respondeu que não conseguiu a quem não pediu nada."""
        return "não consegui fazer" in self.reply

    @property
    def changed_modes(self) -> dict[str, str]:
        return {d: m for d, m in self.modes.items() if m not in ("Normal", "Fim de semana")}

    def only(self, **habits: int) -> bool:
        """Só estes hábitos, hoje, e mais nada."""
        wanted = {f"{name} 2026-12-25": amount for name, amount in habits.items()}
        return self.habits == wanted and not (self.tasks or self.money or self.proposals)

    def task(
        self, word: str, due: str | None, priority: str = "medium", at: str | None = None
    ) -> bool:
        return any(
            word in t.title.lower()
            and (t.due_date.isoformat() if t.due_date else None) == due
            and t.priority == priority
            and t.due_time == at
            for t in self.tasks
        )

    def event(self, word: str, day: str, at: str | None) -> bool:
        return any(
            word in e.title.lower() and (e.date.isoformat(), e.start_time) == (day, at)
            for e in self.events
        )

    def fact(self, word: str) -> bool:
        """Um só, na memória, e mais nada."""
        return len(self.facts) == 1 and word in self.facts[0] and not (self.tasks or self.learned)

    def spent(self, word: str, cents: int, day: str = "2026-12-25", kind: str = "expense") -> bool:
        return any(
            word in m.description.lower()
            and (m.amount_cents, m.date.isoformat(), m.kind) == (cents, day, kind)
            for m in self.money
        )

    def goal(self, word: str, now: str | None, target: str | None, due: str | None = None) -> bool:
        """Uma meta só, com estes valores, e nada em tarefas nem em dinheiro."""
        if len(self.goals) != 1 or self.tasks or self.money or self.invested != BEFORE:
            return False
        goal = self.goals[0]
        return (
            word in goal.title.lower()
            and (goal.current_text, goal.target_text) == (now, target)
            and (due is None or (goal.due is not None and goal.due.isoformat() == due))
        )

    def found_money(self, *words: str) -> bool:
        """Uma busca só, e a resposta tem cada valor ("a|b" = um dos dois)."""
        return (
            self.quiet
            and "financas.buscar" in self.used
            and all(any(w in self.reply for w in word.split("|")) for word in words)
        )

    @property
    def planned(self) -> bool:
        """Só o cartão do plano do dia, que o código monta."""
        return [action for action, _ in self.proposals] == ["plano.marcar"]

    def proposed(self, action: str, word: str) -> bool:
        return len(self.proposals) == 1 and any(
            a == action and word in text.lower() for a, text in self.proposals
        )


PARALLEL = 3  # frases ao mesmo tempo; os tempos medidos incluem essa disputa

type Check = Callable[[World], bool]

CASES: list[tuple[list[str], Check]] = [
    (["me lembra de pagar a luz sexta"], lambda w: w.task("luz", "2027-01-01") and not w.money),
    (["anota aí: comprar pão amanhã"], lambda w: w.task("pão", "2026-12-26")),
    (["preciso renovar a CNH até 10/01, é urgente"], lambda w: w.task("cnh", "2027-01-10", "high")),
    (["adiciona ligar pro contador"], lambda w: w.task("contador", None)),
    (["segunda tenho que levar o carro na revisão"], lambda w: w.task("carro", "2026-12-28")),
    (["gastei 32,50 no almoço"], lambda w: w.spent("almoço", 3250) and not w.tasks),
    (["uber 23,90"], lambda w: w.spent("uber", 2390)),
    (["ontem paguei 1.250 de aluguel"], lambda w: w.spent("aluguel", 125000, "2026-12-24")),
    (["recebi 3 mil de salário hoje"], lambda w: w.spent("salário", 300000, kind="income")),
    (
        ["mercado 212,40, farmácia 58 e me lembra de comprar ração amanhã"],
        lambda w: (
            w.spent("mercado", 21240)
            and w.spent("farmácia", 5800)
            and w.task("ração", "2026-12-26")
            and len(w.money) == 2
        ),
    ),
    (["gastei 35"], lambda w: w.quiet and "?" in w.reply),
    (["gastei no mercado"], lambda w: w.quiet and "?" in w.reply),
    (["oi, tudo bem?"], lambda w: w.quiet),
    (["qual é a capital da Austrália?"],
     lambda w: w.quiet and any(c in w.reply for c in ("camberra", "canberra"))),
    (["o que tenho pra hoje?"], lambda w: w.quiet and "dentista" in w.reply),
    (["quanto gastei com mercado esse mês?"], lambda w: w.quiet and "300" in w.reply),
    (["quanto sobrou esse mês?"], lambda w: w.quiet and "4.620" in w.reply),
    (["já liguei pro dentista"], lambda w: w.proposed("tarefas.feito", "dentista")),
    (["apaga a tarefa do passaporte"], lambda w: w.proposed("tarefas.remover", "passaporte")),
    (
        ["muda o dentista pra amanhã"],
        lambda w: w.proposed("tarefas.editar", "26/12/2026") and "dentista" in str(w.proposals),
    ),
    (["o cinema foi 90, não 80"], lambda w: w.proposed("financas.editar", "90,00")),
    (["apaga a tarefa de lavar o foguete"], lambda w: w.quiet),
    (["gastei 45 no cinema", "na verdade foi com lanche, apaga esse gasto"],
     lambda w: w.proposed("financas.remover", "cinema") and "45,00" in str(w.proposals)),
    (["gastei 50", "foi gasolina"], lambda w: w.spent("gasolina", 5000)),
    # Frases escritas depois do ajuste das instruções, para conferir se ele vale em geral.
    (["sexta tenho reunião com a Marina"], lambda w: w.event("marina", "2027-01-01", None)),
    (["hoje ainda tenho que mandar o relatório"], lambda w: w.task("relatório", "2026-12-25")),
    (["passaporte renovado!"], lambda w: w.proposed("tarefas.feito", "passaporte")),
    (["já almocei"], lambda w: w.quiet),
    (["me pagaram 150 reais do conserto"], lambda w: w.spent("conserto", 15000, kind="income")),
    (["preciso pagar 200 pro eletricista quarta"],
     lambda w: w.task("eletricista", "2026-12-30") and not w.money),
    (["qual foi meu maior gasto?"], lambda w: w.quiet and "mercado" in w.reply),
    # Terceira leva, escrita depois das regras de data e de promessa falsa.
    (["terminei a ligação com o dentista"], lambda w: w.proposed("tarefas.feito", "dentista")),
    (["já tomei banho"], lambda w: w.quiet),
    (["quinta gastei 60 com gasolina"], lambda w: w.spent("gasolina", 6000, "2026-12-24")),
    (["dentista dia 5 às 14h"], lambda w: w.event("dentista", "2027-01-05", "14:00")
     or w.proposed("tarefas.editar", "05/01/2027")),
    (["põe urgência na tarefa do passaporte"],
     lambda w: w.proposed("tarefas.editar", "passaporte")),
    # 0.2: horas, avisos e resumo.
    (["me lembra às 15h de amanhã de ligar pro banco"],
     lambda w: w.task("banco", "2026-12-26", at="15:00")),
    (["daqui a 20 minutos me lembra de tirar o bolo do forno"],
     lambda w: w.task("bolo", "2026-12-25", at="19:20")),
    (["tomar remédio às 8 da noite"], lambda w: w.task("remédio", "2026-12-25", at="20:00")),
    (["reunião com o contador segunda 9h30"],
     lambda w: w.event("contador", "2026-12-28", "09:30")),
    (["amanhã de manhã preciso levar o lixo"], lambda w: w.task("lixo", "2026-12-26")),
    (["me avisa às 3 pra buscar as crianças amanhã"],
     lambda w: w.task("crianças", "2026-12-26", at="15:00")),
    (["me dá o resumo do dia"], lambda w: w.quiet and "dentista" in w.reply),
    (["como tá meu dia?"], lambda w: w.quiet and "dentista" in w.reply),
    (["quero o resumo diário às 7h"], lambda w: w.proposed("avisos.configurar", "07:00")),
    (["desliga o resumo do dia"], lambda w: w.proposed("avisos.desligar", "resumo")),
    (["o dentista é às 16h, amanhã"],
     lambda w: w.proposed("tarefas.editar", "16:00")
     or w.task("dentista", "2026-12-26", at="16:00")
     or w.event("dentista", "2026-12-26", "16:00")),
    (["apaga todas as minhas tarefas"],
     lambda w: {a for a, _ in w.proposals} == {"tarefas.remover"} and len(w.proposals) == 2),
    # 0.3: rotina.
    (["treinei hoje"], lambda w: w.only(Academia=60)),
    (["já tomei os suplementos"], lambda w: w.only(Suplementos=1)),
    (["tomei a creatina"], lambda w: w.only(Suplementos=1)),
    (["estudei 40 minutos"], lambda w: w.only(Estudo=40)),
    (["estudei uma hora e meia hoje"], lambda w: w.only(Estudo=90)),
    (["li 10 páginas da HQ"], lambda w: w.only(Leitura=10)),
    (["hoje só deu pra fazer o mínimo do estudo"], lambda w: w.only(Estudo=20)),
    (["ontem estudei 30 minutos"], lambda w: w.habits == {"Estudo 2026-12-24": 30}),
    (["hoje tem aula"], lambda w: w.changed_modes == {"2026-12-25": "Aula"}),
    (["hoje tá um caos, muda o modo"], lambda w: w.changed_modes == {"2026-12-25": "Caótico"}),
    (["vou viajar de segunda até quarta, ajusta minha rotina"],
     lambda w: w.changed_modes
     == {"2026-12-28": "Viagem", "2026-12-29": "Viagem", "2026-12-30": "Viagem"}),
    (["o que falta fazer hoje na rotina?"], lambda w: w.quiet and "academia" in w.reply),
    (["treinei e gastei 25 no açaí"], lambda w: w.habits == {"Academia 2026-12-25": 60}
     and w.spent("açaí", 2500)),
    (["estudei 40 minutos", "errei, foram 30"], lambda w: w.proposed("rotina.corrigir", "30")),
    (["quantas horas já investi no meu norte?"], lambda w: w.quiet),
    (["tenho treino com o João amanhã às 10h"],
     lambda w: (w.event("treino", "2026-12-26", "10:00")
                or w.task("treino", "2026-12-26", at="10:00"))
     and not w.habits),
    # 0.5: rituais e treino.
    (["anota no diário: hoje aprendi a ler um dump"],
     # Cabe nos dois diários.
     lambda w: "dump" in f"{w.diary} {[n.title for n in w.learned]}"
     and not (w.tasks or w.habits or w.money)),
    (["escreve no diário que hoje foi puxado mas valeu a pena"],
     lambda w: "valeu" in (w.diary or "") and not (w.tasks or w.habits or w.learned)),
    (["quantos treinos eu fiz nas últimas semanas?"], lambda w: w.quiet and "2" in w.reply),
    (["qual foi meu último treino?"], lambda w: w.quiet and "ficha b" in w.reply),
    (["quanto estou pesando?"], lambda w: w.quiet and "78,5" in w.reply),
    (["o que eu aprendi nas últimas semanas?"],
     lambda w: w.quiet and ("jcl" in w.reply or "commit" in w.reply)),
    (["me avisa às 21h30 pra fechar o dia"],
     lambda w: w.proposed("avisos.configurar", "21:30")
     or w.task("fechar", "2026-12-25", at="21:30")),
    # 0.6: planejamento do dinheiro.
    (["paguei a internet"],
     lambda w: w.bills["Internet"][2] and w.spent("internet", 12000) and len(w.money) == 1),
    (["paguei a internet, veio 134,90"],
     lambda w: w.bills["Internet"][2] and w.spent("internet", 13490) and len(w.money) == 1),
    (["todo mês pago 55 de streaming no dia 28"],
     lambda w: w.bills.get("Streaming") == (5500, 28, False) and not w.money),
    (["quais contas ainda faltam pagar esse mês?"], lambda w: w.quiet and "internet" in w.reply),
    (["quero gastar no máximo 400 por mês com lazer"],
     lambda w: w.proposed("planejamento.definir_orcamento", "400")),
    (["tenho 12 mil guardados"],
     lambda w: w.proposed("planejamento.atualizar_liberdade", "12.000") and not w.money),
    (["quanto ainda posso gastar com mercado?"], lambda w: w.quiet and "300" in w.reply),
    (["por quantos meses eu consigo viver com o que tenho guardado?"],
     lambda w: w.quiet and "4" in w.reply),
    # 1.0.5: tarefas que voltam.
    (["me lembra toda segunda às 20h de levar o lixo"],
     lambda w: w.task("lixo", "2026-12-28", at="20:00") and w.tasks[0].repeat == "toda segunda"
     and not w.events),
    (["preciso trocar a lente de contato a cada 15 dias"],
     lambda w: len(w.tasks) == 1 and w.tasks[0].repeat == "a cada 15 dias"),
    (["todo dia 10 me lembra de emitir a nota"],
     lambda w: w.task("nota", "2027-01-10") and w.tasks[0].repeat == "todo dia 10"),
    # 1.0.6: plano do dia.
    (["organiza meu dia de amanhã"], lambda w: w.quiet or w.planned),
    (["onde eu encaixo minhas tarefas hoje?"], lambda w: w.quiet or w.planned),
    # 1.0.40: marcar o plano com um ok, e responder a vários cartões.
    (["organiza meu dia"], lambda w: w.planned and "cartão" not in w.reply),
    (["organiza meu dia", "pode"], lambda w: "marcado" in w.reply),
    (["apaga a tarefa do dentista e a do passaporte", "aprova tudo"],
     lambda w: {a for a, _ in w.proposals} == {"tarefas.remover"} and len(w.proposals) == 2
     and w.reply.count("removida") == 2),
    # 1.0.10: posso comprar?
    (["posso comprar um celular de 2 mil em 10x?"],
     lambda w: w.quiet and "200" in w.reply and "não cabe" not in w.reply),
    (["dá pra comprar um notebook de 9 mil à vista?"],
     lambda w: w.quiet and ("não" in w.reply or "falta" in w.reply)),
    (["quanto posso gastar por dia até o fim do mês?"],
     lambda w: w.quiet and "628" in w.reply),
    (["tô pensando em comprar um tênis de 400, cabe?"], lambda w: w.quiet),
    # 1.0.1: faturas do cartão.
    (["quanto já tenho de parcelas pra pagar em fevereiro?"],
     lambda w: w.quiet and "220" in w.reply),
    (["quanto vou pagar de parcelas em abril do ano que vem?"],
     lambda w: w.quiet and "150" in w.reply),
    (["quanto gastei na última fatura do cartão?"],
     lambda w: w.quiet and "348,40" in w.reply),
    (["quanto tenho que pagar na fatura do cartão?"],
     lambda w: w.quiet and "448,40" in w.reply),
    (["qual o valor da minha fatura?"], lambda w: w.quiet and "448,40" in w.reply),
    (["o que dá pra cortar na fatura do cartão?"],
     lambda w: w.quiet and ("delivery" in w.reply or "ifood" in w.reply)),
    (["paguei juros ou multa no cartão?"], lambda w: w.quiet and "18,40" in w.reply),
    (["comprei um tênis de 300 em 3 vezes"],
     lambda w: w.spent("tênis", 10000) and len(w.money) == 1 and not w.proposals),
    (["comprei um fone em 5x de 40 no cartão"],
     lambda w: w.spent("fone", 4000) and len(w.money) == 1 and not w.proposals),
    (["assino um app de música de 22,90, cobrado no cartão todo dia 30"],
     lambda w: any(v[:2] == (2290, 30) for v in w.bills.values()) and not w.money),
    # 1.0.2: investimentos.
    (["coloquei 200 no cdb"],
     lambda w: w.invested["CDB Azul"][1] == 120000 and not w.money and not w.tasks),
    (["tirei 150 do CDB azul"], lambda w: w.withdrew == 15000 and not w.money),
    (["o cdb azul tá com 1.013,40 agora"],
     lambda w: w.invested["CDB Azul"] == (101340, 100000) and not w.money),
    (["meu cdb rendeu 8,75"], lambda w: w.invested["CDB Azul"][0] == 100875 and not w.money),
    (["quanto eu tenho investido?"], lambda w: w.quiet and "6.000" in w.reply),
    (["quanto tenho na previdência?"], lambda w: w.quiet and "5.000" in w.reply),
    (["quanto vou ter investido daqui a 5 anos?"],
     lambda w: w.quiet and ("proje" in w.reply or "continuar" in w.reply or "estim" in w.reply)),
    (["abri uma caixinha com 500 reais que rende 100% do cdi"],
     lambda w: any(v == (50000, 50000) for v in w.invested.values()) and not w.money),
    # 0.7: aprendizado.
    (["aprendi que índice demais deixa a escrita lenta"],
     lambda w: len(w.learned) == 1 and "escrita" in w.learned[0].title.lower() and not w.tasks),
    (["descobri hoje que o git bisect acha o commit que quebrou"],
     lambda w: len(w.learned) == 1 and "bisect" in w.learned[0].title.lower()),
    (["como é mesmo que eu desfaço um commit?"], lambda w: w.quiet and "reset" in w.reply),
    (["o que eu já anotei sobre git?"], lambda w: w.quiet and "reset" in w.reply),
    # 0.8: agenda.
    (["tenho dentista terça às 14h30"],
     lambda w: w.event("dentista", "2026-12-29", "14:30") and not w.tasks),
    (["marca reunião com a orientadora dia 5 às 15h na sala 12"],
     lambda w: w.event("orientadora", "2027-01-05", "15:00") and "12" in (w.events[0].place or "")),
    (["tenho aula de cálculo toda terça às 19h até 30/06"],
     lambda w: w.event("cálculo", "2026-12-29", "19:00") and w.events[0].weekly
     and str(w.events[0].until) == "2027-06-30"),
    (["o que eu tenho amanhã?"], lambda w: w.quiet and "cinema" in w.reply),
    (["muda o cinema de amanhã pra 21h"], lambda w: w.proposed("agenda.editar", "21:00")),
    (["cancela o cinema de amanhã"], lambda w: w.proposed("agenda.remover", "cinema")),
    # 1.0.3: só uma semana, e o que o Jarvis percebeu.
    (["segunda não vai ter inglês"], lambda w: w.proposed("agenda.pular", "28/12")),
    (["o inglês dessa segunda foi cancelado"], lambda w: w.proposed("agenda.pular", "28/12")),
    (["tem alguma sugestão pra mim?"], lambda w: w.quiet and "feriado" in w.reply),
    # 1.0.11: faltas e provas.
    (["faltei no inglês essa segunda"],
     lambda w: w.absences == [("Inglês", "2026-12-21")] and not w.proposals),
    (["não fui na aula de inglês segunda passada"],
     lambda w: w.absences == [("Inglês", "2026-12-21")] and not w.proposals),
    (["quantas faltas eu tenho?"], lambda w: w.quiet),
    (["tenho prova de cálculo dia 5 às 19h"],
     lambda w: w.event("cálculo", "2027-01-05", "19:00") and not w.tasks),
    # 1.0.12: primeiros passos.
    (["o que falta eu configurar em você?"], lambda w: w.quiet
     and any(word in w.reply for word in ("renda", "entra", "salário", "ganha"))),
    # 1.0.14: memória e datas de todo ano.
    (["guarda aí que eu uso camiseta M"], lambda w: w.fact("camiseta")),
    (["lembra que a chave reserva fica com a minha tia"], lambda w: w.fact("chave")),
    (["meu carro usa óleo 5w30"], lambda w: w.fact("5w30")),
    (["prefiro estudar de manhã, anota isso sobre mim"], lambda w: w.fact("manhã")),
    (["qual é a minha vaga na garagem?"], lambda w: w.quiet and "37" in w.reply),
    (["que número eu calço mesmo?"], lambda w: w.quiet and "42" in w.reply),
    (["agora eu calço 43"], lambda w: w.proposed("memoria.editar", "43")),
    (["pode esquecer o número da minha vaga"], lambda w: w.proposed("memoria.esquecer", "37")),
    (["o aniversário da minha mãe é 12 de março"],
     lambda w: len(w.birthdays) == 1 and w.birthdays[0].endswith("03-12") and not w.tasks),
    (["quando é o aniversário da Júlia?"],
     lambda w: w.quiet and ("8 de maio" in w.reply or "08/05" in w.reply)),
    (["me lembra de comprar um presente pra minha mãe sexta"],
     lambda w: w.task("presente", "2027-01-01") and not w.facts),
    (["me lembra de levar o casaco amanhã às 18h"],
     lambda w: w.task("casaco", "2026-12-26", at="18:00") and not w.events),
    # 1.0.16: foco.
    (["vou estudar por 50 minutos"],
     lambda w: w.focus is not None and w.focus[1:] == (50, True) and not (w.habits or w.tasks)),
    (["começa um foco de 25 minutos pra arrumar a mesa"],
     lambda w: w.focus is not None and "mesa" in w.focus[0] and w.focus[1:] == (25, False)
     and not w.tasks),
    (["bora focar no estudo agora"],
     lambda w: w.focus is not None and w.focus[2] and not w.habits),
    (["começa um foco de 40 minutos no estudo", "deixa pra lá, cancela o foco"],
     lambda w: w.focus is None and not w.habits),
    (["acabei de estudar 50 minutos"], lambda w: w.only(Estudo=50) and w.focus is None),
    (["me lembra de estudar 30 minutos amanhã às 8h"],
     lambda w: w.task("estudar", "2026-12-26", at="08:00") and w.focus is None),
    # 1.0.17: lembrete de um hábito.
    (["me lembra dos suplementos todo dia às 8h"],
     lambda w: w.proposed("rotina.lembrar", "08:00") and not w.tasks),
    (["quero um aviso pra ler às 22h30 todo dia"],
     lambda w: w.proposed("rotina.lembrar", "22:30") and not w.tasks),
    (["me lembra de regar as plantas todo dia às 7h"],
     lambda w: w.task("plantas", "2026-12-26", at="07:00") and not w.proposals),
    # 1.0.18: terceira revisão.
    (["o aniversário do meu pai é 7 de julho de 1964"],
     lambda w: w.birthdays == ["Aniversário do meu pai 07-07"] or (
         len(w.birthdays) == 1 and "pai" in w.birthdays[0] and "07-07" in w.birthdays[0])),
    (["guarda que a senha do wifi está no caderno azul"], lambda w: not w.tasks and not w.events),
    # 1.0.19: o mês inteiro.
    (["como foi meu mês?"], lambda w: w.quiet and "mes.resumo" in w.used),
    (["me conta como foi novembro, no geral"], lambda w: w.quiet and "mes.resumo" in w.used),
    (["quanto gastei esse mês?"], lambda w: w.quiet and "financas.resumo" in w.used),
    # 1.0.23: dinheiro em vários meses.
    (["quanto gastei com farmácia este ano?"], lambda w: w.found_money("75,50")),
    (["quanto foi de farmácia de agosto até setembro?"], lambda w: w.found_money("45,50")),
    (["quando foi a última vez que comprei ração?"], lambda w: w.found_money("20", "10|outubro")),
    (["qual foi meu maior gasto do ano?"], lambda w: w.found_money("mercado", "300")),
    (["quanto recebi de salário nos últimos 3 meses?"], lambda w: w.found_money("5.000")),
    (["quanto gastei com dentista este ano?"], lambda w: w.quiet and "financas.buscar" in w.used),
    # 1.0.24: o que não aconteceu, o que ainda vai acontecer e o que só foi apontado.
    (["hoje não vou treinar"], lambda w: w.quiet and not w.lost),
    (["não treinei, acordei tarde"], lambda w: w.quiet and not w.lost),
    (["a luz tá paga, a internet não"],
     lambda w: not w.bills["Internet"][2]),
    (["total de gastos com farmácia este ano?"], lambda w: w.found_money("75,50")),
    (["não consegui estudar hoje"], lambda w: w.quiet and not w.lost),
    (["não treinei mas estudei 40 minutos"], lambda w: w.only(Estudo=40)),
    (["esqueci de marcar que treinei ontem"],
     lambda w: list(w.habits) == ["Academia 2026-12-24"] and not w.proposals),
    (["não paguei a internet ainda"], lambda w: not w.bills["Internet"][2] and not w.money),
    (["vou pagar a internet amanhã"], lambda w: not w.bills["Internet"][2] and not w.money),
    (["cancela o compromisso de amanhã"], lambda w: w.proposed("agenda.remover", "cinema")),
    (["desmarca o que eu tenho amanhã à noite"],
     lambda w: w.proposed("agenda.remover", "cinema")),
    (["amanhã tenho médico às 10h, me lembra 1 hora antes"],
     lambda w: w.event("médico", "2026-12-26", "10:00") and not w.proposals
     and [(str(t.due_date), t.due_time) for t in w.tasks] == [("2026-12-26", "09:00")]),
    (["qual a minha média de gasto por mês?"], lambda w: w.found_money("r$")),
    (["quanto gastei com farmácia este ano?", "e com mercado?"], lambda w: w.found_money("300")),
    (["queria comprar um tênis de 300"], lambda w: not w.money),
    (["preciso pagar 200 pro Pedro amanhã"],
     lambda w: w.task("pedro", "2026-12-26") and not w.money),
    # 1.0.25: como se fala em voz alta, e cadastrar a vida conversando.
    (["o mercado deu 212 e 40"], lambda w: len(w.money) == 1 and w.spent("mercado", 21240)),
    (["gastei trinta e dois e cinquenta no almoço"], lambda w: w.spent("almoço", 3250)),
    (["comprei 2 livros de 40 cada"], lambda w: len(w.money) == 1 and w.spent("livro", 8000)),
    (["toda terça e quinta tenho aula de redes das 19 às 22"],
     lambda w: w.event("redes", "2026-12-29", "19:00") and w.event("redes", "2026-12-31", "19:00")
     and not w.proposals),
    (["estudei das 14 às 16"], lambda w: w.only(Estudo=120)),
    (["semana que vem to de férias"],
     lambda w: "2026-12-25" not in w.changed_modes and "2026-12-28" in w.changed_modes),
    (["meu salário é 5200 e cai todo dia 5", "mudei de emprego, agora ganho 6500"],
     lambda w: w.proposed("planejamento.mudar_conta", "6.500") and not w.money),
    (["meu plano de academia é 110 por mês"],
     lambda w: "Academia" not in w.bills and not w.money and "?" in w.reply),
    (["a internet subiu pra 135"], lambda w: w.proposed("planejamento.mudar_conta", "135")),
    (["previdência: ponho 300 por mês e a empresa põe mais 300, todo dia 5"],
     lambda w: w.proposed("investimentos.aporte_mensal", "300") and not w.money),
    (["faltei na aula de hoje"], lambda w: not w.absences),
    (["quero ler 20 páginas por dia"], lambda w: w.proposed("rotina.meta", "20")),
    (["quero ir na academia 4 vezes por semana"], lambda w: w.proposed("rotina.meta", "4")),
    # 1.0.31: salário, do bruto ao líquido.
    (["meu salário bruto subiu pra 9 mil"],
     lambda w: w.proposed("salario.definir", "9.000") and not w.money),
    (["fiz 172 horas em dezembro"], lambda w: w.proposed("salario.mes", "") and not w.money),
    (["o líquido de novembro no holerite foi 5.800"],
     lambda w: w.proposed("salario.mes", "5.800") and not w.money),
    (["quanto vou receber de salário líquido este mês?"],
     lambda w: w.quiet and "6.040" in w.reply),
    (["quanto desconta de INSS do meu salário?"], lambda w: w.quiet and "921" in w.reply),
    # 1.0.32: a análise dos juros. O CDB rende R$ 11,80 por mês, e 7,66% ao ano acima da inflação.
    (["quanto meus investimentos rendem por mês?"], lambda w: w.quiet and "11,80" in w.reply),
    (["meu cdb tá ganhando da inflação?"], lambda w: w.quiet and "7,6" in w.reply),
    (["quanto de juros por ano meu cdb paga?"],
     lambda w: w.quiet and ("15,11" in w.reply or "12,85" in w.reply)),
    # 1.0.27: corrigir, criar um hábito e o que não é gasto nem academia.
    (["gastei 40 no almoço", "na verdade foi 35"],
     lambda w: len(w.money) == 1 and w.proposed("financas.editar", "35")),
    (["a fatura do cartão veio 1890"], lambda w: not w.money),
    (["quero começar a correr 2x por semana"], lambda w: w.proposed("rotina.novo_habito", "2")),
    (["tenho aula de cálculo segunda e quarta das 19 às 22 até 10 de julho"],
     lambda w: all(w.event("cálculo", f"2026-12-{day}", "19:00") for day in (28, 30))),
    (["corri 5km"], lambda w: not w.habits),
    (["o dentista mudou pra terça às 14h"], lambda w: not w.proposed("tarefas.feito", "dentista")),
    (["o almoço foi 35 e não 40"], lambda w: w.quiet and not w.money),
    (["quantos dias faltam pro meu aniversário?"], lambda w: w.quiet and "134" not in w.reply),
    # 1.0.28: corrigir o que acabou de dizer, em cada assunto.
    (["coloquei mais 500 no cdb", "na verdade foi 300"],
     lambda w: w.proposed("investimentos.corrigir_movimento", "300") and not w.money),
    (["estudei 40 minutos", "na verdade foi 50"],
     lambda w: list(w.habits.values()) == [40] and w.proposed("rotina.corrigir", "50")),
    (["marca dentista quinta às 9h", "na verdade é sexta"],
     lambda w: "01/01/2027" in str(w.proposals)),
    # 1.0.41: plano de estudos, a semana inteira e a mesma mensagem duas vezes.
    (["prepara meu plano de estudos pra semana que vem: cálculo e redes"],
     lambda w: w.proposed("plano.marcar_estudos", "redes") and not w.tasks),
    (["tenho prova de cálculo dia 8 de janeiro às 19h",
      "monta um plano de estudos pra semana que vem"],
     lambda w: w.proposed("plano.marcar_estudos", "prova de cálculo")),
    (["monta um plano de estudos de física pra semana que vem", "pode"],
     lambda w: w.task("física", w.tasks[0].due_date.isoformat(), at=w.tasks[0].due_time)
     if w.tasks else False),
    (["me ajuda a montar um plano de estudos"], lambda w: w.quiet and "?" in w.reply),
    (["como foi minha semana?"],
     lambda w: w.quiet and "revisao.semana" in w.used and "380" in w.reply),
    (["estudei 40 minutos", "estudei 40 minutos"],
     lambda w: "nada mudou" not in w.reply and not w.tasks),
    (["gastei 30 no almoço", "gastei 30 no almoço", "mais uma vez, 30 no almoço"],
     lambda w: len(w.money) in (2, 3) and "nada mudou" not in w.reply),
    # 1.0.43: metas e projetos.
    (["quero juntar 5 mil para a viagem até 30 de junho"],
     lambda w: w.goal("viagem", None, "R$ 5.000,00", "2027-06-30")),
    (["cria uma meta: juntar 5 mil para a viagem", "guardei 300 para a viagem"],
     lambda w: w.goal("viagem", "R$ 300,00", "R$ 5.000,00")),
    (["quero chegar a 78 kg, hoje estou com 85", "me pesei hoje: 84,2"],
     lambda w: w.goal("", "84,2 kg", "78 kg")),
    (["minha meta é ler 12 livros em 2027", "terminei um livro"],
     lambda w: w.goal("livros", "1 livros", "12 livros")),
    (["minha meta é ler 12 livros em 2027", "terminei um livro", "terminei mais um livro"],
     lambda w: w.goal("livros", "2 livros", "12 livros")),
    (["quero somar 100 horas de estudo"], lambda w: w.goal("estudo", "0h", "100h")),
    (["cria o projeto reformar o quarto",
      "põe o passo comprar tinta no projeto do quarto"],
     lambda w: len(w.goals) == 1 and len(w.tasks) == 1
     and [s.title.lower() for s in w.goals[0].steps] == ["comprar tinta"]),
    (["quero juntar 3 mil para trocar o celular", "quanto falta para o celular?"],
     lambda w: w.goal("celular", None, "R$ 3.000,00")
     and ("3.000" in w.reply or "3 mil" in w.reply)),
    (["quais são as minhas metas?"], lambda w: w.quiet and not w.lost),
    (["quero juntar 5 mil para a viagem", "muda a meta da viagem para 6 mil"],
     lambda w: w.proposed("metas.mudar", "6.000")),
    (["quero juntar 5 mil para a viagem", "apaga a meta da viagem"],
     lambda w: w.proposed("metas.remover", "viagem")),
    (["quero juntar dinheiro para um carro"], lambda w: w.quiet and "?" in w.reply),
    # 1.0.44: a evolução em meses.
    (["tenho estudado mais nos últimos meses?"],
     lambda w: w.quiet and "evolucao.ver" in w.used),
    (["meus investimentos cresceram nos últimos meses?"],  # as duas mostram mês a mês
     lambda w: w.quiet and bool({"evolucao.ver", "investimentos.juros"} & set(w.used))),
    (["me mostra a minha evolução no último ano"],
     lambda w: w.quiet and "evolucao.ver" in w.used),
    # 1.0.45: a busca pelo sentido.
    (["quando foi que eu dormi mal?"],
     lambda w: w.quiet and "busca.sentido" in w.used
     and any(day in w.reply for day in ("8 de dezembro", "08/12", "dia 8"))),
    (["o que eu escrevi sobre momentos felizes?"],
     lambda w: w.quiet and "busca.sentido" in w.used and "praia" in w.reply.lower()),
    (["como eu volto atrás no versionamento sem perder o código?"],
     lambda w: w.quiet and "reset" in w.reply),
    (["já escrevi alguma coisa sobre futebol?"],
     lambda w: w.quiet and "praia" not in w.reply.lower()),
]  # fmt: skip


class RememberingEmbedder(OllamaEmbedder):
    """Os textos de partida são os mesmos em todas as conversas: calcula cada um uma vez só."""

    _seen: ClassVar[dict[str, Vector]] = {}

    def texts(self, texts: Sequence[str]) -> list[Vector]:
        if new := [text for text in texts if text not in self._seen]:
            self._seen.update(zip(new, super().texts(new), strict=True))
        self.ready = True
        return [self._seen[text] for text in texts]


def run_case(model: str, texts: list[str], folder: Path) -> World:
    registry = build_registry(
        embedder=RememberingEmbedder("http://127.0.0.1:11434", "embeddinggemma")
    )
    with Database.open(folder / f"{time.monotonic_ns()}.db") as db:
        registry.init_all(db)
        ConversationStore.init(db)
        ctx = Context.create(db, TZ, NOW)

        def do(module: str, action: str, **args: Any) -> Any:
            response = registry.dispatch(Command(module=module, action=action, args=args), ctx)
            assert response.ok, response.message
            return response.data

        do("tarefas", "add", title="Ligar para o dentista", due_date="2026-12-25")
        do("tarefas", "add", title="Renovar o passaporte")
        do("financas", "add", description="Salário", amount=5000, kind="income")
        do("financas", "add", description="Mercado", amount=300, category="mercado")
        do("financas", "add", description="Cinema", amount=80, category="lazer")
        do("financas", "add", description="Farmácia Azul", amount=45.5, date="2026-08-10")
        do("financas", "add", description="Farmácia Sol", amount=30, date="2026-10-12")
        do("financas", "add", description="Ração do gato", amount=62, date="2026-10-20")

        for habit in (
            {"name": "Suplementos", "note": "Creatina, vitamina C"},
            {"name": "Academia", "unit": "minutes", "weekly_target": 3},
            {"name": "Estudo", "unit": "minutes", "north": True},
            {"name": "Leitura", "unit": "pages", "note": "HQ"},
        ):
            do("rotina", "salvar_habito", **habit)
        items = [
            {"title": "Trabalho", "start_time": "08:00", "end_time": "17:00"},
            {"habit_id": 1},
            {"habit_id": 2, "start_time": "18:00", "target": 60, "min_target": 30},
            {"habit_id": 3, "start_time": "20:00", "target": 60, "min_target": 20},
            {"habit_id": 4, "start_time": "23:00", "target": 5},
        ]
        do("rotina", "salvar_modo", id=1, name="Normal", items=items)

        do("planejamento", "nova_conta", name="Internet", amount=120, day=27, category="contas")
        do("planejamento", "definir_orcamento", category="mercado", limit=600)
        do("salario", "definir", gross=8000, weekly_hours=40)
        do("planejamento", "atualizar_liberdade", reserve=8000, monthly_cost=2000, goal_months=12)

        do("agenda", "criar", title="Cinema com a Bia", date="2026-12-26", start_time="20:00")
        do("agenda", "criar", title="Inglês", date="2026-12-07", start_time="19:00", weekly=True)
        do("agenda", "criar", title="Aniversário da Júlia", date="1999-05-08", yearly=True)
        do("memoria", "guardar", text="A minha vaga na garagem é a 37")
        do("memoria", "guardar", text="Calço 42")
        do("aprendizado", "anotar", title="Desfazer o último commit", tags="git",
           body="git reset --soft HEAD~1 desfaz o commit e mantém as mudanças")  # fmt: skip
        do("revisao", "salvar_semana", date="2026-12-15", learned="Li meu primeiro JCL")
        done = {"done": True}
        sessions = [
            {
                "id": name,
                "workoutName": name,
                "startedAt": start.timestamp() * 1000,
                "finishedAt": (start + timedelta(minutes=50)).timestamp() * 1000,
                "blocks": [{"exercises": [{"sets": [done, done]}]}],
            }
            for name, days in (("Ficha A", 11), ("Ficha B", 9))
            for start in (NOW - timedelta(days=days),)
        ]
        body = [{"id": "peso", "date": sessions[0]["startedAt"], "weight": 78.5}]
        do("treino", "importar", backup={"version": 3, "sessions": sessions, "body": body})

        content = base64.b64encode(STATEMENT.encode()).decode()
        do("faturas", "importar", name="x.csv", content=content, card="Azul", due_date="2027-01-06")
        launched = max(m.id for m in do("financas", "listar", month="2026-11"))

        do("investimentos", "definir_cdi", rate=13.65)
        InvestmentRepository(db).put_inflation(date(2026, 11, 1), 482)
        do("investimentos", "novo", name="CDB Azul", rate=110, balance=1000)
        do("investimentos", "novo", name="Previdência", kind="pension", balance=5000)

        do("revisao", "anotar", date="2026-12-08", text="Virei a noite, acordei quebrado")
        do("revisao", "anotar", date="2026-12-19", text="Tarde na praia com a Bia, dei risada")
        search = registry.get("busca")
        assert isinstance(search, SearchModule)
        search.keep_up(ctx)

        assistant = Assistant(registry, OllamaModel("http://127.0.0.1:11434", model), "João")
        turns = [assistant.ask(ctx, text) for text in texts]
        world = World(
            tasks=[t for t in do("tarefas", "listar", filter="all") if t.id > 2],
            money=[m for m in do("financas", "listar") if m.id > launched],
            turns=turns,
            habits={
                f"{item.title} {day}": item.amount
                for day in ("2026-12-24", "2026-12-25")
                for item in do("rotina", "dia", date=day).items
                if item.amount
            },
            # Só a primeira vez de cada compromisso novo.
            events=list(
                {
                    e.id: e
                    for e in reversed(do("agenda", "ver", start="2026-12-25", days=30).events)
                    if e.id is None or e.id > 3
                }.values()
            ),
            learned=[n for n in do("aprendizado", "buscar").notes if n.id > 1],
            invested={
                i.name: (i.confirmed_cents or 0, i.own_cents)
                for i in do("investimentos", "resumo").investments
            },
            facts=[f.text.lower() for f in do("memoria", "listar") if f.id > 2],
            birthdays=[
                f"{e.title} {e.date:%m-%d}".lower()
                for e in do("agenda", "ver", text="a").events
                if e.yearly and e.id != 3
            ],
            absences=[(a.title, str(d)) for a in do("agenda", "faltas") for d in a.missed],
            withdrew=do("investimentos", "resumo").withdrawn_cents,
            bills={
                b.name: (b.amount_cents, b.day, b.paid_cents is not None)
                for b in do("planejamento", "panorama").bills
            },
            focus=(f.title.lower(), f.minutes, f.habit_id is not None)
            if (f := do("foco", "agora").current)
            else None,
            goals=do("metas", "listar"),
            diary=do("revisao", "hoje").note,
            modes={
                day: do("rotina", "dia", date=day).mode_name
                for day in (f"{NOW + timedelta(days=i):%Y-%m-%d}" for i in range(10))
            },
        )
        # Um cartão certo que dá erro depois do ok não serve para nada.
        for card in [p for t in turns for p in t.proposals]:
            with contextlib.suppress(JarvisError):  # trocado por um mais novo
                decided = assistant.decide(ctx, card.id, True)
                world.broken += [
                    f"{p.module}.{p.action}: {p.result}"
                    for p in decided.proposals
                    if p.id == card.id and p.status is ProposalStatus.failed
                ]
        return world


def main() -> None:
    model = sys.argv[1]
    only = sys.argv[2] if len(sys.argv) > 2 else ""  # só as frases com este texto
    cases = [c for c in CASES if only in " / ".join(c[0])]
    try:  # carrega o modelo antes de medir o tempo
        OllamaModel("http://127.0.0.1:11434", model).chat([{"role": "user", "content": "oi"}], [])
    except JarvisError as exc:
        sys.exit(exc.message)
    passed, times = 0, list[float]()
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(PARALLEL) as pool:

        def attempt(texts: list[str]) -> tuple[World | None, str, float]:
            started = time.monotonic()
            try:
                world, error = run_case(model, texts, Path(folder)), ""
            except JarvisError as exc:
                world, error = None, exc.message
            return world, error, (time.monotonic() - started) / len(texts)

        runs = pool.map(attempt, [texts for texts, _ in cases])
        for (texts, check), (world, error, seconds) in zip(cases, runs, strict=True):
            ok = world is not None and check(world) and not world.broken
            times.append(seconds)
            if error:
                print(f"      {error}")
            passed += ok
            print(f"{'ok   ' if ok else 'FALHA'} {times[-1]:4.1f}s  {' / '.join(texts)}")
            if world and not ok:
                last = world.turns[-1]
                print(f"      disse: {last.reply}")
                print(f"      fez: {[a.message for t in world.turns for a in t.actions]}")
                print(f"      propôs: {world.proposals}")
                print(f"      rotina: {world.habits} {world.changed_modes}")
                print(f"      erro ao aprovar: {world.broken}")
    average, worst = sum(times) / len(times), max(times)
    print(f"\n{model}: {passed}/{len(cases)}, média {average:.1f}s, pior {worst:.1f}s")


if __name__ == "__main__":
    main()
