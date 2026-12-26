"""Aconteceu, não aconteceu ou não está claro. Frases da revisão independente e do dia a dia."""

import pytest

from jarvis.assistant.told import Told, mentions, told

YES = [
    ("Academia", "treinei"),
    ("Academia", "hoje tem treino feito"),
    ("Academia", "treinei perna hoje"),
    ("Academia", "consegui treinar, não acredito"),
    ("Academia", "treinei agora vou dormir"),
    ("Academia", "esqueci de marcar que treinei ontem"),
    ("Academia", "esqueci de colocar o treino de ontem"),
    ("Academia", "preciso que você marque o treino"),
    ("Academia", "marca o treino e me lembra que preciso comprar pão"),
    ("Academia", "treinei, pode marcar?"),
    ("Academia", "não foi fácil, mas treinei"),
    ("Treino", "treino concluído, agora preciso de um banho"),
    ("Água", "bati a meta de água, agora vou estudar"),
    ("Estudo", "não treinei, mas estudei 40 minutos"),
    ("Estudo", "estudei 40 minutos sem parar"),
    ("Estudo", "concluí o estudo, vou dormir"),
    ("Estudo", "terminei o estudo e vou jantar"),
    ("Leitura", "li 10 páginas, não precisa lembrar"),
    ("Leitura", "quero registrar 30 minutos de leitura"),
    ("Leitura", "cumpri a leitura, sem pressa"),
    ("Suplementos", "tomei a creatina, menos o magnésio"),
    ("Suplementos", "não tomei café mas tomei os suplementos"),
    ("Internet", "paguei a internet"),
    ("Internet", "internet paga"),
    ("Internet", "já paguei a internet, não precisa lembrar"),
    ("Internet", "paguei a internet e vou pagar a luz amanhã"),
    ("Internet", "quero dar baixa na internet"),
    ("Aluguel", "transferi o aluguel, falta só a luz"),
    ("Salário", "o salário caiu, não acredito"),
    ("Luz", "luz paga, internet não"),
    ("Luz", "debitou a luz sem avisar"),
    ("Água", "já paguei a água, vou pagar a luz amanhã"),
    ("#3", "paguei"),
]
NO = [
    ("Academia", "hoje não vou treinar"),
    ("Academia", "hoje não treinei, acordei tarde"),
    ("Academia", "não treinei, cheguei tarde do trabalho"),
    ("Academia", "não fiz o treino, fui no cinema"),
    ("Academia", "sem treino hoje, viajei"),
    ("Academia", "pulei a academia hoje, tava chovendo"),
    ("Academia", "terminei o trabalho e vou treinar"),
    ("Academia", "cheguei agora, vou treinar"),
    ("Academia", "treino amanhã"),
    ("Academia", "treinei hoje?"),
    ("Estudo", "não consegui estudar hoje"),
    ("Estudo", "não estudei, 2 dias seguidos"),
    ("Estudo", "não estudei, trabalhei até tarde"),
    ("Estudo", "almocei, vou estudar 30 minutos"),
    ("Estudo", "queria ter estudado hoje"),
    ("Leitura", "não li, dormi cedo"),
    ("Leitura", "hoje foi sem leitura"),
    ("Suplementos", "esqueci de tomar os suplementos"),
    ("Internet", "não paguei a internet ainda"),
    ("Internet", "não paguei a internet, 90 reais"),
    ("Internet", "paguei a internet?"),
    ("Internet", "luz paga, internet não"),
    ("Internet", "falta pagar a internet"),
    ("Luz", "não paguei a luz ainda, fiquei sem dinheiro"),
    ("Luz", "a luz não foi paga e venceu dia 10"),
    ("Luz", "já paguei a água, vou pagar a luz amanhã"),
    ("Luz", "vou pagar a luz, a água já foi paga"),
    ("Luz", "pago a luz amanhã"),
    ("Luz", "me lembra de pagar a luz sexta"),
]
UNCLEAR = [
    ("Meditação", "não consegui sentar, mas respirei 5 minutos"),
    ("#3", "recebi, não acredito"),
]


BILLS = ("Internet", "Luz", "Água", "#3", "Aluguel", "Netflix")


@pytest.mark.parametrize(
    ("subject", "said", "answer"),
    [
        *((*case, Told.yes) for case in YES),
        *((*case, Told.no) for case in NO),
        *((*case, Told.unclear) for case in UNCLEAR),
    ],
)
def test_told(subject: str, said: str, answer: Told) -> None:
    assert told(said, subject, money=subject in BILLS) is answer


@pytest.mark.parametrize(
    ("said", "habit", "cited"),
    [
        ("corri 5km", "Academia", False),
        ("corri 5km", "Cardio", True),
        ("joguei futebol", "Esporte", True),
        ("treinei peito", "Musculação", True),
        ("li 10 páginas", "Leitura", True),
        ("fiz tudo hoje", "Leitura", True),
        ("terminei o relatório", "Estudo", False),
    ],
)
def test_the_habit_was_cited(said: str, habit: str, cited: bool) -> None:
    assert mentions(said, habit) is cited


@pytest.mark.parametrize(
    ("subject", "said", "answer"),
    [
        ("Internet", "paguei tudo menos a internet", Told.no),
        ("Internet", "quase paguei a internet hoje mas o app caiu", Told.unclear),
        ("Internet", "acho que paguei a internet", Told.unclear),
        ("Internet", "ia pagar a internet mas acabou o dinheiro", Told.no),
        ("Academia", "fiz tudo hoje, só faltou a academia", Told.no),
        ("Academia", "fiz tudo menos academia", Told.no),
        ("Academia", "furei o treino hoje", Told.no),
        ("Academia", "perdi o treino de hoje", Told.no),
        ("Academia", "academia fechada hoje", Told.no),
        ("Academia", "tentei treinar mas tava fechado", Told.no),
        ("Academia", "era pra ter treinado hoje", Told.no),
        ("Academia", "to indo treinar", Told.no),
        ("Academia", "daqui a pouco treino", Told.no),
        ("Academia", "fui na academia mas nao treinei", Told.unclear),
        ("Academia", "paguei 110 da academia", Told.unclear),
        ("Academia", "meu irmão treinou hoje", Told.unclear),
        ("Academia", "academia", Told.unclear),
        ("Academia", "academia 40 min", Told.yes),
        ("Leitura", "hoje não treinei só li 20 páginas", Told.yes),
        ("Internet", "paguei a internet me lembra de pagar a luz amanhã", Told.yes),
        ("Estudo", "não fui na academia fiquei estudando", Told.yes),
        ("Academia", "hoje nao treinei ontem sim", Told.unclear),
        ("Sem açúcar", "fiquei sem açúcar hoje", Told.yes),
        ("Não fumar", "não fumei hoje", Told.yes),
        ("Dieta", "não furei a dieta", Told.yes),
        ("Dieta", "nao sai da dieta hoje", Told.yes),
        ("Dieta", "furei a dieta", Told.no),
    ],
)
def test_the_seventh_review(subject: str, said: str, answer: Told) -> None:
    assert told(said, subject, money=subject in BILLS) is answer


@pytest.mark.parametrize(
    ("habit", "said"),
    [
        ("Corrida", "corri hoje"),
        ("Correr", "corri hoje"),
        ("Meditação", "meditei 10 minutos"),
        ("Meditar", "fiz minha meditação"),
        ("Ler", "li 20 páginas"),
        ("Natação", "nadei hoje"),
        ("Caminhada", "caminhei 30 minutos"),
        ("Alongamento", "alonguei"),
        ("Yoga", "fiz ioga"),
        ("Cardio", "pedalei 40 minutos"),
        ("Não fumar", "não fumei hoje"),
        ("Água", "bebi 2 litros"),
    ],
)
def test_the_verb_of_the_habit(habit: str, said: str) -> None:
    assert mentions(said, habit) and told(said, habit) is Told.yes
