"""Agenda: compromissos próprios e calendários assinados. FIXED_NOW é terça-feira, 17/11/2026."""

from datetime import date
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
    said = ok(dispatch, "faltar", title="calculo")  # sem dia: a última aula, que é hoje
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
    data = ok(dispatch, "faltar", title="Cálculo").data
    assert [d.day for d in data.missed] == [12] and data.classes == 13
    refused = dispatch("agenda", "faltar", title="Cálculo", date="2026-11-17")
    assert refused.message == "Não houve Cálculo em 17/11."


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
