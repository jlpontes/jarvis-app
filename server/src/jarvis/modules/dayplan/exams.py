"""Reconhece provas e entregas pelo título. Regras simples: dá para explicar cada acerto."""

import re
from datetime import date
from enum import StrEnum

from jarvis.core.module import Context
from jarvis.core.text import plain
from jarvis.modules.agenda.module import events_between
from jarvis.modules.agenda.repository import AgendaRepository
from jarvis.modules.tasks.models import TaskFilter
from jarvis.modules.tasks.repository import TaskRepository

# "Prova de vida", "corrigir provas" e "corrida P3" não pedem estudo.
_EXAM = re.compile(r"\b(provas?|vestibular|certificacao)\b|^p[1-4]\b|\bp[1-4] d[eao]\b")
_NOT_EXAM = re.compile(
    r"\bprovas? (de|do) (vida|fogo|conceito|roupas?|vestidos?|ternos?|bolos?|doces?)\b"
    r"|\bprovas? de (ciclismo|natacao|corrida|atletismo|triatlo|triathlon|remo|surfe|resistencia)\b"
    r"|\ba prova d(e |.)(agua|suor|som|bala|choque|falhas?|poeira|vento|chuva|criancas?)\b"
    r"|\bcertificacao digital\b|\brenovar\b"
    r"|\b(corrigir|aplicar|elaborar|resultados?|notas?|gabarito|inscricao|corrida|treino)\b"
)
# Palavras que servem para muita coisa: só com uma matéria ou um sinal de faculdade junto.
_MAYBE_EXAM = re.compile(r"\b(avaliac(ao|oes)|exames?|testes?)\b")
_MAYBE_DELIVERY = re.compile(r"\b(entreg(a|ar)|trabalho|projeto|apresentacao)\b")
_DELIVERY = re.compile(r"\b(seminario|tcc|monografia)\b")
_SCHOOL = re.compile(r"\b(bimestral|semestral|parcial|disciplina|materia|faculdade)\b")
_HOMEWORK = re.compile(
    r"\bentreg(a|ar)\b.*\b(trabalho|relatorio|projeto|artigo|lista|atividade|redacao|resenha)\b"
)
STUDY = re.compile(r"\b(estud(ar|o)|revisar|revisao|adiantar)\b")
_GENERIC = {
    *("prova", "provas", "avaliacao", "exame", "teste", "entrega", "entregar", "trabalho"),
    *("projeto", "seminario", "apresentacao", "relatorio", "lista", "atividade", "aula", "aulas"),
    *("final", "finais", "parcial", "bimestral", "semestral", "substitutiva", "recuperacao"),
    *("para", "sobre", "estudar", "estudo", "revisar", "adiantar", "laboratorio", "introducao"),
}


class Work(StrEnum):
    exam = "exam"
    delivery = "delivery"


def subject_words(title: str) -> set[str]:
    """As palavras que dizem a matéria: "Prova final de Física" → {"fisica"}."""
    return {w for w in re.findall(r"\w+", plain(title)) if len(w) > 3} - _GENERIC


def kind_of(title: str, subjects: set[str]) -> Work | None:
    """`subjects`: as palavras das matérias que estão na agenda toda semana."""
    name = plain(title)
    if STUDY.search(name) or _NOT_EXAM.search(name):
        return None
    school = bool(_SCHOOL.search(name)) or bool(subject_words(title) & subjects)
    if _EXAM.search(name) or (school and _MAYBE_EXAM.search(name)):
        return Work.exam
    if _DELIVERY.search(name) or _HOMEWORK.search(name):
        return Work.delivery
    return Work.delivery if school and _MAYBE_DELIVERY.search(name) else None


def exams_until(ctx: Context, last: date) -> list[tuple[str, date, Work]]:
    """As provas e entregas até `last`, na agenda ou nas tarefas, da mais próxima em diante."""
    events = events_between(ctx, ctx.today, last)
    subjects = {
        word for row in AgendaRepository(ctx.db).weekly() for word in subject_words(row.title)
    }
    found = [(e.title, e.date) for e in events if not e.weekly]
    found += [
        (t.title, t.due_date)
        for t in TaskRepository(ctx.db).list(TaskFilter.pending, ctx.today)
        if t.due_date and t.due_date <= last and not t.repeat
    ]
    # A mesma prova na agenda e nas tarefas é uma só.
    once = {(plain(title), day): (title, day) for title, day in reversed(found)}
    return [
        (title, day, work)
        for title, day in sorted(once.values(), key=lambda pair: (pair[1], pair[0]))
        if day > ctx.today and (work := kind_of(title, subjects))
    ]
