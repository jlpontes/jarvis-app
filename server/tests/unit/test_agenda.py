"""Agenda: compromissos próprios e calendários assinados. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import SecretStr

from jarvis.core.config import Settings
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context
from jarvis.modules.agenda.feeds import fetch
from jarvis.modules.agenda.models import NoArgs, ViewArgs
from jarvis.modules.agenda.module import AgendaModule
from tests.conftest import FIXED_NOW, Dispatch

CALENDAR = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//teste//PT
BEGIN:VEVENT
UID:aula
SUMMARY:Banco de dados
LOCATION:Sala 3
DTSTART;TZID=America/Sao_Paulo:20261103T190000
DTEND;TZID=America/Sao_Paulo:20261103T220000
RRULE:FREQ=WEEKLY;UNTIL=20261202T000000Z
EXDATE;TZID=America/Sao_Paulo:20261124T190000
END:VEVENT
BEGIN:VEVENT
UID:utc
SUMMARY:Chamada
DTSTART:20261119T013000Z
DTEND:20261119T023000Z
END:VEVENT
BEGIN:VEVENT
UID:viagem
SUMMARY:Viagem
DTSTART;VALUE=DATE:20261120
DTEND;VALUE=DATE:20261123
END:VEVENT
BEGIN:VEVENT
UID:cancelado
SUMMARY:Cancelado
STATUS:CANCELLED
DTSTART;VALUE=DATE:20261120
END:VEVENT
END:VCALENDAR
""".replace("\n", "\r\n").encode()
SECRET = "https://calendario.example/segredo-abc/basic.ics"


def ok(dispatch: Dispatch, action: str, **args: Any) -> Any:
    response = dispatch("agenda", action, **args)
    assert response.ok, response.message
    return response


def test_weekly_event_repeats_until_its_end(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Cálculo", date="2026-11-03", start_time="19h", end_time="22:00",
       weekly=True, until="2026-12-01")  # fmt: skip
    ok(dispatch, "criar", title="Almoço", date="2026-11-24", start_time="12:00", place="Centro")
    data = ok(dispatch, "ver", days=30).data
    assert [(e.date.day, e.title) for e in data.events] == [
        (17, "Cálculo"), (24, "Almoço"), (24, "Cálculo"), (1, "Cálculo")
    ]  # fmt: skip
    assert "terça 24/11 12:00 Almoço (Centro) #2" in ok(dispatch, "ver", days=30).message
    assert ok(dispatch, "ver", start="2026-12-02").data.events == []
    assert [e.date for e in ok(dispatch, "ver", start="2026-11-03", days=1).data.events] == [
        date(2026, 11, 3)
    ]


def test_edit_and_remove(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Prova", date="2026-11-20", start_time="19:00", end_time="21:00")
    moved = ok(dispatch, "editar", id=1, start_time="21:30").data
    assert (moved.start_time, moved.end_time) == ("21:30", None)  # o fim antigo não serve mais
    assert ok(dispatch, "editar", id=1, start_time=None, place="Sala 2").data.start_time is None
    for bad in ({}, {"title": None}, {"end_time": "10:00"}, {"until": "2026-12-01", "weekly": True,
                "date": "2026-12-02"}):  # fmt: skip
        assert not dispatch("agenda", "editar", id=1, **bad).ok
    ok(dispatch, "remover", id=1)
    assert not dispatch("agenda", "remover", id=1).ok


@pytest.mark.parametrize(
    "args",
    [
        {"end_time": "10:00"},
        {"start_time": "10:00", "end_time": "09:00"},
        {"until": "2026-12-01"},
        {"weekly": True, "until": "2026-11-01"},
    ],
)
def test_refuses_what_makes_no_sense(dispatch: Dispatch, args: dict[str, Any]) -> None:
    assert not dispatch("agenda", "criar", title="x", date="2026-11-20", **args).ok


def test_signed_calendar_is_read_with_repeats_and_zones(db: Database, settings: Settings) -> None:
    answers: list[bytes | Exception] = [CALENDAR]

    def fake(url: str) -> bytes:
        assert url == SECRET
        answer = answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    module = AgendaModule({"Faculdade": SecretStr(SECRET)}, fake)
    module.init(db)
    ctx = Context.create(db, settings.zone, FIXED_NOW)

    def seen() -> list[tuple[int, str, str | None, str | None]]:
        data = module.ver(ctx, ViewArgs(days=20)).data
        assert data is not None
        return [(e.date.day, e.title, e.start_time, e.end_time) for e in data.events]

    module.atualizar(ctx, NoArgs())
    expected = [
        (17, "Banco de dados", "19:00", "22:00"),
        (18, "Chamada", "22:30", "23:30"),  # em UTC já é dia 19
        (20, "Viagem", None, None),
        (21, "Viagem", None, None),
        (22, "Viagem", None, None),
        (1, "Banco de dados", "19:00", "22:00"),  # a aula do dia 24 foi cancelada
    ]
    assert seen() == expected

    for failure in (JarvisError("sem resposta do calendário"), b"<html>bloqueado</html>"):
        answers[0] = failure
        response = module.atualizar(ctx, NoArgs())
        assert response.message == "Não consegui atualizar: Faculdade." and seen() == expected
        assert response.data is not None
        feed = response.data.feeds[0]
        assert feed.error and SECRET not in feed.error and feed.fetched_at is not None

    AgendaModule().sync(ctx)  # saiu da configuração: some da agenda
    assert seen() == []


def test_only_safe_addresses_are_fetched() -> None:
    for url in ("http://calendario.example/a.ics", "file:///etc/passwd"):
        with pytest.raises(JarvisError, match="https"):
            fetch(url)


def test_calendar_addresses_come_from_the_settings(settings: Settings) -> None:
    text = f"Pessoal={SECRET}?a=b  Faculdade=webcal://x.example/y  torto"
    feeds = settings.model_copy(update={"calendars": SecretStr(text)}).calendar_feeds
    assert list(feeds) == ["Pessoal", "Faculdade"]
    assert feeds["Pessoal"].get_secret_value() == f"{SECRET}?a=b"
    assert SECRET not in repr(feeds)


def semester(dispatch: Dispatch, title: str = "Cálculo") -> None:
    """Terça e quinta, sete semanas: 14 dias de aula."""
    for day, until in (("2026-11-03", "2026-12-15"), ("2026-11-05", "2026-12-17")):
        ok(dispatch, "criar", title=title, date=day, start_time="19:00", weekly=True, until=until)


def test_absences_count_against_the_limit(dispatch: Dispatch) -> None:
    semester(dispatch)
    said = ok(dispatch, "faltar", title="calculo", date="2026-11-17")
    assert said.message == (
        "Falta em 17/11. Cálculo: 1 falta em 14 dias de aula, limite 3; ainda dá para faltar 2."
    )
    ok(dispatch, "faltar", title="Cálculo", date="2026-11-12")
    ok(dispatch, "faltar", title="Cálculo", date="2026-11-12")  # repetir não conta duas vezes
    [data] = ok(dispatch, "faltas").data
    assert [d.day for d in data.missed] == [12, 17] and data.left == 1
    shown = ok(dispatch, "ver", start="2026-11-12", days=7).data.events
    assert [(e.date.day, e.missed) for e in shown] == [(12, True), (17, True)]

    ok(dispatch, "faltar", title="Cálculo", date="2026-11-10")
    assert "o limite chegou" in ok(dispatch, "faltas").message
    ok(dispatch, "faltar", title="Cálculo", date="2026-11-05")
    assert "passou do limite" in ok(dispatch, "faltas").message
    undone = ok(dispatch, "faltar", title="Cálculo", date="2026-11-05", missed=False)
    assert undone.message.startswith("Presença em 05/11.") and undone.data.left == 0


def test_a_class_that_did_not_happen_is_not_an_absence(dispatch: Dispatch) -> None:
    semester(dispatch)
    ok(dispatch, "pular", id=1, date="2026-11-17")
    data = ok(dispatch, "faltar", title="Cálculo").data  # sem dia: a última que teve
    assert [d.day for d in data.missed] == [12] and data.classes == 13
    refused = dispatch("agenda", "faltar", title="Cálculo", date="2026-11-17")
    assert refused.message == "Não houve Cálculo em 17/11."
    # Cancelada depois de marcada: a falta deixa de contar, e volta se a aula voltar.
    ok(dispatch, "pular", id=2, date="2026-11-12")
    [after] = ok(dispatch, "faltas").data
    assert after.missed == [] and after.classes == 12
    ok(dispatch, "faltar", title="Cálculo", date="2026-11-12", missed=False)
    assert "Não há falta" in dispatch("agenda", "faltar", title="Cálculo", missed=False).message


def test_absence_needs_a_known_class(dispatch: Dispatch) -> None:
    assert "Não achei" in dispatch("agenda", "faltar", title="Cálculo").message
    semester(dispatch, "Cálculo I")
    semester(dispatch, "Cálculo II")
    assert "Mais de uma" in dispatch("agenda", "faltar", title="cálculo").message
    future = dispatch("agenda", "faltar", title="Cálculo II", date="2026-11-19")
    assert future.message == "Essa aula ainda não aconteceu."


def test_without_the_end_of_the_semester_there_is_no_limit(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Inglês", date="2026-11-03", weekly=True)
    assert ok(dispatch, "faltas").data == []
    said = ok(dispatch, "faltar", title="1")
    assert said.data.limit is None and "não sei o limite" in said.message
    ok(dispatch, "faltar", title="Inglês", missed=False)
    assert ok(dispatch, "faltas").data == []


def test_without_a_day_the_absence_is_in_the_last_class_held(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Física", date="2026-10-26", start_time="19:00", weekly=True,
       until="2026-12-14")  # fmt: skip
    # Dia 3: a segunda anterior foi Finados, então vale a de 26/10.
    after_holiday = datetime(2026, 11, 3, 15, 0, tzinfo=UTC)
    assert ok(dispatch, "faltar", title="Física", now=after_holiday).message.startswith(
        "Falta em 26/10."
    )
    # Dia 9, ao meio-dia: a aula de hoje, às 19h, ainda não aconteceu.
    today = datetime(2026, 11, 9, 15, 0, tzinfo=UTC)
    assert "Falta em 26/10" in ok(dispatch, "faltar", title="Física", now=today).message
    night = datetime(2026, 11, 9, 23, 0, tzinfo=UTC)
    assert "Falta em 09/11" in ok(dispatch, "faltar", title="Física", now=night).message


def test_two_classes_in_one_night_are_one_day(dispatch: Dispatch) -> None:
    for start in ("19:00", "20:50"):
        ok(dispatch, "criar", title="Cálculo", date="2026-11-03", start_time=start, weekly=True,
           until="2026-12-15")  # fmt: skip
    data = ok(dispatch, "faltar", title="Cálculo", date="2026-11-10").data
    assert (data.classes, data.limit, len(data.missed), data.left) == (7, 1, 1, 0)
    assert ok(dispatch, "faltar", title="Cálculo", date="2026-11-10", missed=False).data.left == 1


def test_an_absence_survives_a_change_of_day(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Redes", date="2026-11-02", weekly=True, until="2026-12-16")
    ok(dispatch, "faltar", title="Redes", date="2026-11-09")
    ok(dispatch, "editar", id=1, date="2026-11-18")
    [data] = ok(dispatch, "faltas").data
    assert len(data.missed) == 1 and data.classes == 6
    ok(dispatch, "faltar", title="Redes", date="2026-11-09", missed=False)
    assert ok(dispatch, "faltas").data[0].missed == []


def test_last_semester_stays_out(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Cálculo I", date="2026-08-03", weekly=True, until="2026-11-09")
    ok(dispatch, "criar", title="Inglês", date="2026-08-04", weekly=True, until="2026-11-10")
    ok(dispatch, "faltar", title="Inglês", date="2026-11-10")
    ok(dispatch, "criar", title="Cálculo II", date="2026-11-11", weekly=True, until="2026-12-16")
    ok(dispatch, "criar", title="Inglês", date="2026-11-11", weekly=True, until="2026-12-16")
    said = ok(dispatch, "faltar", title="cálculo")
    assert said.data.title == "Cálculo II"
    english = next(a for a in ok(dispatch, "faltas").data if a.title == "Inglês")
    assert english.missed == [] and english.classes == 6


def test_a_birthday_comes_back_every_year(dispatch: Dispatch) -> None:
    said = ok(dispatch, "criar", title="Aniversário da Ana", date="2026-03-12", yearly=True)
    assert said.message == "Na agenda: sexta 12/03 dia todo Aniversário da Ana, todo ano #1"
    assert said.data.date == date(2027, 3, 12)
    for start in ("2027-03-10", "2031-03-10"):
        [event] = ok(dispatch, "ver", start=start).data.events
        assert (event.title, event.yearly, event.weekly) == ("Aniversário da Ana", True, False)
    assert ok(dispatch, "ver", start="2025-03-10").data.events == []
    # Um período que passa pela virada do ano.
    ok(dispatch, "criar", title="Aniversário do Beto", date="1990-01-02", yearly=True)
    [event] = ok(dispatch, "ver", start="2026-12-28").data.events
    assert event.date == date(2027, 1, 2)
    assert "não é de toda semana" in dispatch("agenda", "pular", id=1, date="2027-03-12").message


def test_a_leap_day_birthday_is_never_lost(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Aniversário da Bia", date="2024-02-29", yearly=True)
    assert ok(dispatch, "ver", start="2027-02-25").data.events[0].date == date(2027, 2, 28)
    assert ok(dispatch, "ver", start="2028-02-25").data.events[0].date == date(2028, 2, 29)


def test_weekly_or_yearly(dispatch: Dispatch) -> None:
    both = dispatch("agenda", "criar", title="X", date="2026-11-17", weekly=True, yearly=True)
    assert not both.ok
    ok(dispatch, "criar", title="Jantar", date="2026-11-17", weekly=True, until="2026-12-15")
    changed = ok(dispatch, "editar", id=1, yearly=True).data
    assert (changed.weekly, changed.yearly, changed.until) == (False, True, None)
    assert ok(dispatch, "editar", id=1, weekly=True).data.yearly is False


def test_find_when_something_is(dispatch: Dispatch) -> None:
    ok(dispatch, "criar", title="Aniversário da Ana", date="2026-03-12", yearly=True)
    ok(dispatch, "criar", title="Prova de Cálculo", date="2026-12-10", start_time="19:00")
    said = ok(dispatch, "ver", text="aniversario ana")
    assert said.message == "sexta 12/03/2027 dia todo Aniversário da Ana, todo ano #1"
    assert ok(dispatch, "ver", text="cálculo").data.events[0].date == date(2026, 12, 10)
    assert ok(dispatch, "ver", text="dentista").message == "Nada na agenda com “dentista”."
