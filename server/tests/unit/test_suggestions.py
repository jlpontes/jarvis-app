"""Sugestões, feriados e o modo pela agenda. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from jarvis.core.database import Database
from jarvis.core.holidays import holiday
from jarvis.core.module import Context
from jarvis.modules.agenda.repository import AgendaRepository
from jarvis.modules.suggestions import offers
from tests.conftest import FIXED_NOW, Dispatch

NORMAL, CLASS, TRAVEL, CHAOTIC, WEEKEND = 1, 2, 3, 4, 5


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    return response


def titles(dispatch: Dispatch, now: datetime = FIXED_NOW) -> list[str]:
    return [s.title for s in ok(dispatch, "sugestoes", "listar", now=now).data]


def mode(dispatch: Dispatch, day: str) -> tuple[str, str, str | None]:
    plan = ok(dispatch, "rotina", "dia", date=day).data
    return plan.mode_name, str(plan.mode_source), plan.mode_label


def test_holidays() -> None:
    assert holiday(date(2027, 2, 9)) == "Carnaval"  # Páscoa de 2027: 28/03
    assert holiday(date(2027, 3, 26)) == "Sexta-feira Santa"
    assert holiday(date(2027, 5, 27)) == "Corpus Christi"
    assert holiday(date(2027, 1, 1)) == "Confraternização Universal"
    assert holiday(date(2027, 1, 2)) is None


def test_quiet_without_anything_to_say(dispatch: Dispatch) -> None:
    assert titles(dispatch) == []  # rotina vazia: o feriado do dia 20 não muda nada


def test_holiday_mode(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_modo", id=NORMAL, name="Normal", items=[{"title": "Trabalho"}])
    assert titles(dispatch) == ["Sexta, 20/11 é feriado: Consciência Negra"]
    assert mode(dispatch, "2026-11-20") == ("Normal", "default", None)
    done = ok(dispatch, "sugestoes", "aceitar", key="holiday-mode").data
    assert done.left == [] and done.can_undo
    assert mode(dispatch, "2026-11-20") == ("Fim de semana", "agenda", "Consciência Negra")
    # O que a pessoa escolhe à mão continua valendo mais.
    ok(dispatch, "rotina", "modo", mode="Caótico", date="2026-11-20")
    assert mode(dispatch, "2026-11-20")[0] == "Caótico"

    ok(dispatch, "sugestoes", "desfazer", key="holiday-mode")
    assert mode(dispatch, "2026-12-25")[0] == "Normal"
    assert titles(dispatch) == []  # desfeita: só volta a sugerir daqui a uma semana


def test_class_changes_the_mode_until_it_is_skipped(dispatch: Dispatch) -> None:
    ok(
        dispatch,
        "agenda",
        "criar",
        title="Cálculo",
        date="2026-11-17",
        start_time="19:00",
        weekly=True,
        until="2026-12-15",
    )
    assert titles(dispatch) == ["“Cálculo” está na agenda toda terça"]
    ok(dispatch, "sugestoes", "aceitar", key="mode:calculo")
    assert mode(dispatch, "2026-11-24") == ("Aula", "agenda", "Cálculo")
    assert mode(dispatch, "2026-11-25")[0] == "Normal"
    assert mode(dispatch, "2026-12-22")[0] == "Normal"  # acabou o semestre

    said = ok(dispatch, "agenda", "pular", id=1, date="2026-11-24")
    assert "Não tem Cálculo em 24/11" in said.message
    assert mode(dispatch, "2026-11-24")[0] == "Normal"
    shown = ok(dispatch, "agenda", "ver", start="2026-11-24", days=8).data.events
    assert [(e.date.day, e.skipped) for e in shown] == [(24, True), (1, False)]
    ok(dispatch, "agenda", "voltar", id=1, date="2026-11-24")
    assert mode(dispatch, "2026-11-24")[0] == "Aula"


def test_skip_only_what_happens(dispatch: Dispatch) -> None:
    ok(dispatch, "agenda", "criar", title="Dentista", date="2026-11-18")
    ok(dispatch, "agenda", "criar", title="Inglês", date="2026-11-18", weekly=True)
    assert "não é de toda semana" in dispatch("agenda", "pular", id=1, date="2026-11-18").message
    assert "não acontece" in dispatch("agenda", "pular", id=2, date="2026-11-19").message


def test_common_events_are_not_a_class(dispatch: Dispatch) -> None:
    ok(dispatch, "agenda", "criar", title="Terapia", date="2026-11-18", start_time="10:00",
       weekly=True)  # fmt: skip
    ok(dispatch, "agenda", "criar", title="Jantar", date="2026-11-19", start_time="20:00")
    assert titles(dispatch) == []
    ok(dispatch, "agenda", "criar", title="Viagem para a praia", date="2026-11-21")
    assert titles(dispatch) == ["“Viagem para a praia” está na agenda para sábado, 21/11"]


def test_weekly_event_on_a_holiday(dispatch: Dispatch) -> None:
    ok(dispatch, "agenda", "criar", title="Inglês", date="2026-11-13", start_time="10:00",
       weekly=True)  # fmt: skip
    assert titles(dispatch) == ["“Inglês” cai no feriado de sexta, 20/11"]
    ok(dispatch, "sugestoes", "aceitar", key="skip:1:2026-11-20")
    events = ok(dispatch, "agenda", "ver", days=7).data.events
    assert [e.skipped for e in events] == [True]


def test_late_tasks_come_to_today_and_back(dispatch: Dispatch) -> None:
    for day in (10, 11):
        ok(dispatch, "tarefas", "add", title=f"t{day}", due_date=f"2026-11-{day}")
    assert titles(dispatch) == []
    ok(dispatch, "tarefas", "add", title="t12", due_date="2026-11-12", due_time="10:00")
    key = "late"
    ok(dispatch, "sugestoes", "aceitar", key=key)
    tasks = ok(dispatch, "tarefas", "listar").data
    assert {t.due_date.day for t in tasks} == {17}
    ok(dispatch, "sugestoes", "desfazer", key=key)
    tasks = ok(dispatch, "tarefas", "listar").data
    assert {t.due_date.day for t in tasks} == {10, 11, 12}
    assert titles(dispatch) == []  # desfeita: "agora não"


def test_a_no_is_remembered_and_can_be_taken_back(dispatch: Dispatch) -> None:
    for day in (10, 11, 12):
        ok(dispatch, "tarefas", "add", title=f"t{day}", due_date=f"2026-11-{day}")
    title = "3 tarefas de dias anteriores"
    assert ok(dispatch, "sugestoes", "dispensar", key="late", forever=True).data.can_undo
    assert titles(dispatch, FIXED_NOW + timedelta(days=1)) == []  # amanhã também não
    assert ok(dispatch, "sugestoes", "desfazer", key="late").message == "Voltou."
    assert titles(dispatch) == [title]
    assert "Não há o que desfazer" in dispatch("sugestoes", "desfazer", key="late").message
    # Aceita hoje; se outras se acumularem, pode oferecer de novo.
    ok(dispatch, "sugestoes", "aceitar", key="late")
    assert titles(dispatch) == []
    assert titles(dispatch, FIXED_NOW + timedelta(days=1)) == [title]


def test_later_comes_back_and_never_does_not(dispatch: Dispatch) -> None:
    ok(dispatch, "agenda", "criar", title="Aula de violão", date="2026-11-18", weekly=True)
    key = "mode:aula de violao"
    ok(dispatch, "sugestoes", "dispensar", key=key)
    assert titles(dispatch) == []
    week_later = datetime(2026, 11, 24, 15, tzinfo=UTC)
    assert len(titles(dispatch, week_later)) == 1
    ok(dispatch, "sugestoes", "dispensar", key=key, forever=True)
    assert titles(dispatch, week_later + timedelta(days=30)) == []
    assert not dispatch("sugestoes", "aceitar", key=key).ok


def test_one_broken_rule_does_not_hide_the_others(
    dispatch: Dispatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(ctx: Context) -> Any:
        raise RuntimeError("defeito")

    monkeypatch.setattr(
        "jarvis.modules.suggestions.module.SOURCES", [broken, offers.mode_from_agenda]
    )
    ok(dispatch, "agenda", "criar", title="Aula de violão", date="2026-11-18", weekly=True)
    assert len(titles(dispatch)) == 1


# --- Dinheiro ---


def spend(dispatch: Dispatch, text: str, amount: str, day: str, **more: Any) -> int:
    args = {"description": text, "amount": amount, "date": day, **more}
    return ok(dispatch, "financas", "add", **args).data.id


def bill(dispatch: Dispatch, index: int = 0, month: str = "2026-11") -> Any:
    return ok(dispatch, "planejamento", "panorama", month=month).data.bills[index]


def test_same_amount_under_another_name(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "nova_conta", name="Academia", amount=110, day=20)
    spend(dispatch, "Smartfit Paulista", "110", "2026-11-16")
    assert titles(dispatch) == ["“Smartfit Paulista”, R$ 110,00, é Academia?"]
    ok(dispatch, "sugestoes", "aceitar", key="pay:1:1")
    assert bill(dispatch).paid_cents == 11000
    # Confirmado uma vez, vale para os próximos meses, mesmo com reajuste.
    spend(dispatch, "SMARTFIT PAULISTA", "129", "2026-12-16")
    assert bill(dispatch, month="2026-12").paid_cents == 12900
    # O mesmo nome com um valor muito diferente é outra coisa.
    spend(dispatch, "Smartfit Paulista", "900", "2027-01-16")
    assert bill(dispatch, month="2027-01").paid_cents is None

    ok(dispatch, "sugestoes", "desfazer", key="pay:1:1")
    assert bill(dispatch).paid_cents is None
    assert len(ok(dispatch, "financas", "listar", month="2026-11").data) == 1


def test_two_candidates_would_be_a_guess(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "nova_conta", name="Academia", amount=110, day=20)
    spend(dispatch, "Mercado", "110", "2026-11-15")
    spend(dispatch, "Loja", "110", "2026-11-16")
    assert titles(dispatch) == []


def test_three_months_in_a_row_look_like_a_bill(dispatch: Dispatch) -> None:
    spend(dispatch, "Escola de Dança", "150", "2026-09-10")
    spend(dispatch, "Escola de Dança", "150", "2026-10-11")
    for day in ("2026-09-05", "2026-10-15", "2026-11-02"):  # dia muda demais
        spend(dispatch, "Farmácia Vida", "50", day)
    assert titles(dispatch) == []
    spend(dispatch, "Escola de Dança", "155", "2026-11-10")
    assert titles(dispatch) == ["Escola de Dança parece uma conta fixa"]
    ok(dispatch, "sugestoes", "aceitar", key="bill:escoladedanca")
    december = bill(dispatch, month="2026-12")
    assert (december.name, december.amount_cents, december.day) == ("Escola de Dança", 15500, 10)
    assert titles(dispatch) == []
    ok(dispatch, "sugestoes", "desfazer", key="bill:escoladedanca")
    assert ok(dispatch, "planejamento", "panorama", month="2026-12").data.bills == []


def test_a_break_in_the_months_is_not_a_bill(dispatch: Dispatch) -> None:
    for day in ("2026-08-10", "2026-09-10", "2026-11-10"):
        spend(dispatch, "Escola de Dança", "150", day)
    assert titles(dispatch) == []


def test_income_on_its_day(dispatch: Dispatch) -> None:
    salary = {"name": "Salário", "amount": 3000, "day": 18, "kind": "income"}
    ok(dispatch, "planejamento", "nova_conta", **salary)
    assert titles(dispatch) == []
    next_day = FIXED_NOW + timedelta(days=2)
    assert titles(dispatch, next_day) == ["Salário já entrou?"]
    key = "income:1:2026-11"
    ok(dispatch, "sugestoes", "aceitar", key=key, now=next_day)
    entry = ok(dispatch, "financas", "listar", month="2026-11").data[0]
    assert (entry.kind, entry.date) == ("income", date(2026, 11, 18))
    ok(dispatch, "sugestoes", "desfazer", key=key, now=next_day)
    assert ok(dispatch, "financas", "listar", month="2026-11").data == []


def test_reserve_and_investments_get_old(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "atualizar_liberdade", reserve=1000)
    ok(dispatch, "investimentos", "novo", name="CDB Azul", kind="other", balance=1500)
    assert titles(dispatch) == []
    later = FIXED_NOW + timedelta(days=40)
    shown = ok(dispatch, "sugestoes", "listar", now=later).data
    assert [s.link for s in shown] == ["/investimentos", None]
    done = ok(dispatch, "sugestoes", "aceitar", key=shown[0].key, now=later)
    assert not done.data.can_undo and len(done.data.left) == 1
    assert len(titles(dispatch, later + timedelta(days=1))) == 1
    assert len(titles(dispatch, later + timedelta(days=7))) == 2  # abriu e não conferiu: volta
    ok(dispatch, "sugestoes", "aceitar", key=shown[1].key, now=later)
    freedom = ok(dispatch, "planejamento", "panorama", now=later).data.freedom
    assert freedom.reserve_cents == 150000
    ok(dispatch, "sugestoes", "desfazer", key=shown[1].key, now=later)
    freedom = ok(dispatch, "planejamento", "panorama", now=later).data.freedom
    assert freedom.reserve_cents == 100000


def test_old_training_backup(dispatch: Dispatch) -> None:
    backup: dict[str, Any] = {
        "version": 3,
        "sessions": [],
        "body": [],
        "exportedAt": "2026-11-17T12:00:00.000Z",
    }
    ok(dispatch, "treino", "importar", backup=backup)
    assert titles(dispatch, FIXED_NOW + timedelta(days=10)) == []
    assert titles(dispatch, FIXED_NOW + timedelta(days=11)) == ["Seus treinos aqui estão velhos"]


def test_close_the_day_at_once(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Suplementos")
    ok(dispatch, "rotina", "salvar_habito", name="Leitura", unit="pages")
    ok(dispatch, "rotina", "salvar_modo", id=NORMAL, name="Normal",
       items=[{"habit_id": 1}, {"habit_id": 2, "target": 10}])  # fmt: skip
    assert ok(dispatch, "revisao", "hoje").data.usual == []
    for day in (10, 11, 12, 13, 16):
        ok(dispatch, "rotina", "registrar", habit="Suplementos", date=f"2026-11-{day}")
        ok(dispatch, "rotina", "registrar", habit="Leitura", date=f"2026-11-{day}")
    # Fim de semana não pede o hábito; leitura tem quantidade, então nunca vem marcada.
    assert ok(dispatch, "revisao", "hoje").data.usual == [1]

    ok(dispatch, "revisao", "salvar_dia", text="Dia bom.")
    done = ok(dispatch, "revisao", "fechar_dia", habits=[1, 2])
    assert done.message == "Dia fechado. Registrado: Suplementos, Leitura."
    assert done.data.note == "Dia bom."  # sem texto, a nota fica
    plan = ok(dispatch, "rotina", "dia").data
    assert (plan.kept, plan.expected) == (2, 2)
    assert "não faz parte" in dispatch("revisao", "fechar_dia", habits=[99], text="x").message
    assert ok(dispatch, "revisao", "hoje").data.note == "Dia bom."  # tudo ou nada


def test_undo_skips_what_was_deleted(dispatch: Dispatch) -> None:
    for name in ("Um", "Dois", "Três"):
        ok(dispatch, "tarefas", "add", title=name, due_date="2026-11-13")
    key = next(s.key for s in ok(dispatch, "sugestoes", "listar").data if s.key.startswith("late"))
    ok(dispatch, "sugestoes", "aceitar", key=key)
    ok(dispatch, "tarefas", "remover", id=2)
    ok(dispatch, "sugestoes", "desfazer", key=key)
    days = {str(t.due_date) for t in ok(dispatch, "tarefas", "listar").data}
    assert days == {"2026-11-13"}


def exam(dispatch: Dispatch, title: str, day: str, **more: Any) -> None:
    ok(dispatch, "agenda", "criar", title=title, date=day, **more)


def study(dispatch: Dispatch) -> list[Any]:
    found = ok(dispatch, "sugestoes", "listar").data
    return [s for s in found if s.key.startswith("study:")]


def test_study_blocks_before_an_exam(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-24", start_time="19:00")
    exam(dispatch, "Jantar", "2026-11-18", start_time="18:00", end_time="21:30")
    [offer] = study(dispatch)
    assert offer.title == "“Prova de Cálculo” é terça, 24/11"
    # Quarta não tem hora livre à noite; sexta é feriado e vale desde as 9h.
    assert offer.detail == (
        "Separar 50 minutos antes? Quinta, 19/11, às 18:00; sábado, 21/11, às 09:00;"
        " segunda, 23/11, às 18:00."
    )
    done = ok(dispatch, "sugestoes", "aceitar", key=offer.key).data
    tasks = ok(dispatch, "tarefas", "listar").data
    assert done.can_undo and [(t.title, str(t.due_date), t.due_time) for t in tasks] == [
        ("Estudar: Prova de Cálculo", "2026-11-19", "18:00"),
        ("Estudar: Prova de Cálculo", "2026-11-21", "09:00"),
        ("Estudar: Prova de Cálculo", "2026-11-23", "18:00"),
    ]
    assert study(dispatch) == []
    ok(dispatch, "tarefas", "remover", id=tasks[0].id)  # apagar uma não impede desfazer
    ok(dispatch, "sugestoes", "desfazer", key=offer.key)
    assert ok(dispatch, "tarefas", "listar").data == []


@pytest.mark.parametrize(
    ("title", "day", "offered"),
    [
        ("P2 de Física", "2026-11-20", True),
        ("Entrega do trabalho de Redes", "2026-11-20", True),
        ("Avaliação física", "2026-11-20", False),
        ("Prova de roupa", "2026-11-20", False),
        ("Estudar para a prova", "2026-11-20", False),
        ("Dentista", "2026-11-20", False),
        ("Prova final de Química", "2026-11-20", True),
        ("Seminário de História", "2026-11-20", True),
        ("Entregar relatório de estágio", "2026-11-20", True),
        ("Avaliação bimestral", "2026-11-20", True),
        *(
            (title, "2026-11-20", False)
            for title in (
                "Entrega do sofá",
                "Receber entrega da loja",
                "Entregar as chaves",
                "Avaliação médica",
                "Avaliação do imóvel",
                "Avaliação de desempenho",
                "Prova de vida",
                "Corrigir provas",
                "Aplicar prova do 2º ano",
                "Resultado da prova",
                "Corrida P3",
                "Exame de sangue",
                "Projeto da cozinha",
            )
        ),
        ("Prova de História", "2026-11-18", False),  # é amanhã: não há dia no meio
        ("Prova de História", "2026-12-10", False),  # ainda longe
    ],
)
def test_what_counts_as_an_exam(dispatch: Dispatch, title: str, day: str, offered: bool) -> None:
    exam(dispatch, title, day)
    assert bool(study(dispatch)) is offered


def test_who_already_planned_is_left_alone(dispatch: Dispatch) -> None:
    ok(dispatch, "tarefas", "add", title="Prova de Cálculo", due_date="2026-11-24")
    assert len(study(dispatch)) == 1  # uma tarefa com prazo também vale
    ok(dispatch, "tarefas", "add", title="Estudar cálculo", due_date="2026-11-20")
    assert study(dispatch) == []


def test_two_exams_do_not_share_the_same_hour(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Cálculo", "2026-11-19")
    exam(dispatch, "Prova de História", "2026-11-19")
    ok(dispatch, "sugestoes", "aceitar", key=study(dispatch)[0].key)
    ok(dispatch, "sugestoes", "aceitar", key=study(dispatch)[0].key)
    assert [t.due_time for t in ok(dispatch, "tarefas", "listar").data] == ["18:00", "18:50"]


def test_a_calendar_that_stopped(dispatch: Dispatch, db: Database) -> None:
    repo = AgendaRepository(db)
    repo.replace_feed("Faculdade", [], FIXED_NOW - timedelta(hours=20))
    repo.feed_failed("Faculdade", "sem resposta")
    assert titles(dispatch) == []  # uma falha passageira não incomoda
    later = FIXED_NOW + timedelta(hours=5)
    assert titles(dispatch, later) == ["O calendário Faculdade parou de atualizar"]
    repo.replace_feed("Faculdade", [], later)
    assert titles(dispatch, later) == []


def test_subjects_of_the_week_help_to_recognize(dispatch: Dispatch) -> None:
    exam(dispatch, "Redes de computadores", "2026-11-12", weekly=True, until="2026-12-17")
    for title in ("Avaliação de Redes", "Trabalho de Redes", "Exame de sangue"):
        exam(dispatch, title, "2026-11-20")
    assert len(study(dispatch)) == 2
    ok(dispatch, "sugestoes", "aceitar", key=study(dispatch)[0].key)


def test_organizing_one_exam_keeps_the_offer_of_the_other(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova final de Física", "2026-11-23")
    exam(dispatch, "Prova final de Química", "2026-11-25")
    ok(dispatch, "sugestoes", "aceitar", key=study(dispatch)[0].key)
    assert [s.title for s in study(dispatch)] == ["“Prova final de Química” é quarta, 25/11"]


def test_undo_keeps_what_was_already_studied(dispatch: Dispatch) -> None:
    exam(dispatch, "Prova de Física", "2026-11-23")
    offer = study(dispatch)[0].key
    ok(dispatch, "sugestoes", "aceitar", key=offer)
    ok(dispatch, "tarefas", "feito", id=1)
    ok(dispatch, "sugestoes", "desfazer", key=offer)
    assert [t.id for t in ok(dispatch, "tarefas", "listar", filter="all").data] == [1]


def gifts(dispatch: Dispatch) -> list[Any]:
    found = ok(dispatch, "sugestoes", "listar").data
    return [s for s in found if s.key.startswith("gift:")]


def test_a_birthday_offers_a_reminder_in_time(dispatch: Dispatch) -> None:
    exam(dispatch, "Aniversário da Ana", "1990-11-25", yearly=True)
    exam(dispatch, "Meu aniversário", "1990-11-20", yearly=True)
    exam(dispatch, "Aniversário do Beto", "1990-12-20", yearly=True)
    [offer] = gifts(dispatch)
    assert offer.title == "“Aniversário da Ana” é quarta, 25/11"
    ok(dispatch, "sugestoes", "aceitar", key=offer.key)
    [task] = ok(dispatch, "tarefas", "listar").data
    assert (task.title, task.due_date) == (
        "Presente ou mensagem: Aniversário da Ana",
        date(2026, 11, 22),
    )
    assert gifts(dispatch) == []
    ok(dispatch, "sugestoes", "desfazer", key=offer.key)
    assert ok(dispatch, "tarefas", "listar").data == []


def test_a_birthday_in_two_days_reminds_tomorrow(dispatch: Dispatch) -> None:
    exam(dispatch, "Aniversário da Ana", "1990-11-19", yearly=True)
    assert "quarta, 18/11" in gifts(dispatch)[0].detail
