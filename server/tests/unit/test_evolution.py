"""Os gráficos no tempo: só o que foi registrado, sem zero inventado."""

import itertools
from datetime import date, datetime, timedelta
from typing import Any

from jarvis.core.database import Database
from jarvis.modules.evolution.buckets import buckets
from jarvis.modules.evolution.models import Evolution, Period, Series
from tests.conftest import FIXED_NOW, Dispatch

TODAY = date(2026, 11, 17)  # terça-feira


def ok(dispatch: Dispatch, module: str, action: str, **args: Any) -> Any:
    response = dispatch(module, action, **args)
    assert response.ok, response.message
    data: Any = response.data
    return data


def ago(days: int) -> datetime:
    return FIXED_NOW - timedelta(days=days)


def see(dispatch: Dispatch, key: str, period: str = "quarter") -> Series:
    data: Evolution = ok(dispatch, "evolucao", "ver", period=period)
    return next(s for s in data.series if s.key.startswith(key))


def test_the_intervals_touch_and_end_today() -> None:
    weeks = buckets(Period.quarter, TODAY)
    assert len(weeks) == 13 and weeks[-1].start == date(2026, 11, 16)
    assert len(buckets(Period.half, TODAY)) == 26
    months = buckets(Period.year, TODAY)
    assert len(months) == 12 and months[0].start == date(2025, 12, 1)
    assert months[-1].end == date(2026, 11, 30)
    for span in (weeks, months):
        assert all(b.start == a.end + timedelta(days=1) for a, b in itertools.pairwise(span))


def test_nothing_recorded_is_an_empty_screen(dispatch: Dispatch) -> None:
    response = dispatch("evolucao", "ver")
    assert response.ok and response.data is not None and response.data.series == []
    assert "Ainda não há registros" in response.message


def test_before_the_first_record_there_is_no_zero(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Estudo", unit="minutes")
    for days, minutes in ((21, 60), (20, 30), (7, 45), (0, 20)):
        day = (TODAY - timedelta(days=days)).isoformat()
        ok(dispatch, "rotina", "registrar", habit="Estudo", amount=minutes, date=day)
    study = see(dispatch, "habit")
    # A semana sem registro no meio vale zero; as de antes do começo não têm valor.
    assert [p.value for p in study.points[-5:]] == [None, 90, 0, 45, 20]
    assert [p.text for p in study.points[-5:]] == ["sem registro", "1h30", "0h", "45 min", "20 min"]
    assert [p.open for p in study.points[-2:]] == [False, True]
    assert study.notes == []  # três semanas inteiras não fazem uma média de quatro


def test_the_averages_leave_the_current_week_out(dispatch: Dispatch) -> None:
    ok(dispatch, "rotina", "salvar_habito", name="Leitura", unit="pages")
    for week in range(1, 9):
        day = (date(2026, 11, 16) - timedelta(weeks=week)).isoformat()
        amount = 20 if week <= 4 else 10
        ok(dispatch, "rotina", "registrar", habit="Leitura", amount=amount, date=day)
    ok(dispatch, "rotina", "registrar", habit="Leitura", amount=500)
    assert see(dispatch, "habit").notes == [
        "Média das últimas 4 semanas inteiras: 20 páginas por semana. Nas 4 anteriores: 10 páginas."
    ]


def test_tasks_count_on_the_day_of_the_person(dispatch: Dispatch) -> None:
    task = ok(dispatch, "tarefas", "add", title="x")
    # Domingo, 15/11, às 23h em São Paulo já é segunda em UTC.
    ok(dispatch, "tarefas", "feito", id=task.id, now=datetime.fromisoformat("2026-11-16T02:00Z"))
    assert [p.value for p in see(dispatch, "tasks").points[-2:]] == [1, 0]
    ok(dispatch, "aprendizado", "anotar", title="Uma ideia")
    assert see(dispatch, "learnings").points[-1].text == "1 anotação"


def test_investments_say_what_was_put_in_and_what_it_earned(
    dispatch: Dispatch, db: Database
) -> None:
    db.execute("INSERT INTO cdi_rates (date, rate) VALUES ('2026-01-01', 1400)")
    ok(dispatch, "investimentos", "novo", name="CDB", rate=100, balance=1000, now=ago(60))
    ok(dispatch, "investimentos", "movimentar", investment="CDB", amount=500, now=ago(30))
    ok(dispatch, "investimentos", "atualizar", investment="CDB", balance=1530, now=ago(8))
    line = see(dispatch, "invested")
    known = [p for p in line.points if p.value is not None]
    assert line.points[0].value is None and known[0].value is not None
    assert known[-1].end == TODAY and known[-1].estimated
    assert "você pôs R$ 500,00" in line.notes[0] and "rendeu R$ 3" in line.notes[0]
    assert "CDB, em 18/09/2026" in line.notes[1]
    assert len(see(dispatch, "invested", "year").points) == 12
    assert "(com estimativa)" in dispatch("evolucao", "ver").message


def test_the_reserve_keeps_the_last_value_told(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "atualizar_liberdade", reserve=1000, now=ago(20))
    ok(dispatch, "planejamento", "atualizar_liberdade", reserve=1500, now=ago(1))
    line = see(dispatch, "reserve")
    assert [p.value for p in line.points[-4:]] == [100_000, 100_000, 100_000, 150_000]
    assert not line.points[-1].estimated


def test_the_text_for_the_ai_has_the_sums_ready(dispatch: Dispatch) -> None:
    ok(dispatch, "planejamento", "atualizar_liberdade", reserve=1000, now=ago(20))
    ok(dispatch, "planejamento", "atualizar_liberdade", reserve=1500)
    text = dispatch("evolucao", "ver").message
    assert "R$ 1.000,00; hoje R$ 1.500,00" in text and "None" not in text
