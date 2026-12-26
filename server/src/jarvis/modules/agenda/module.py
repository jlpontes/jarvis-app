"""Módulo "agenda": compromissos com dia e hora, e calendários assinados só para ler."""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

from pydantic import SecretStr, ValidationError

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.holidays import holiday
from jarvis.core.module import Context, Module, action
from jarvis.core.text import WEEKDAYS, plain
from jarvis.modules.agenda import feeds, migrations
from jarvis.modules.agenda.models import (
    Agenda,
    CreateArgs,
    EditArgs,
    Event,
    Holiday,
    IdArgs,
    NoArgs,
    SkipArgs,
    ViewArgs,
)
from jarvis.modules.agenda.repository import AgendaRepository, EventRow

log = logging.getLogger(__name__)

# O que fica copiado dos calendários assinados.
PAST = timedelta(days=35)
AHEAD = timedelta(days=180)
WEEK = timedelta(weeks=1)


def _occurrences(row: EventRow, start: date, end: date) -> list[Event]:
    days = [row.date]
    if row.weekly:
        # A primeira semana que toca o período, sem andar uma por uma desde o começo.
        skipped = max(0, (start - row.date).days + 6) // 7
        first = row.date + skipped * WEEK
        last = min(end, row.until) if row.until else end
        days = [first + i * WEEK for i in range(max(0, (last - first).days // 7 + 1))]
    return [
        Event(
            key=f"{row.id}:{day}",
            id=row.id,
            title=row.title,
            date=day,
            start_time=row.start_time,
            end_time=row.end_time,
            place=row.place,
            weekly=row.weekly,
            until=row.until,
            source=None,
        )
        for day in days
        if start <= day <= end
    ]


def all_events(db: Database, start: date, end: date) -> list[Event]:
    """Em ordem de dia e hora; o que dura o dia todo vem primeiro. Inclui os `skipped`."""
    repo = AgendaRepository(db)
    skips = repo.skips(start, end)
    own = [
        e.model_copy(update={"skipped": (row.id, e.date) in skips})
        for row in repo.own(start, end)
        for e in _occurrences(row, start, end)
    ]
    events = [*own, *repo.external(start, end)]
    return sorted(events, key=lambda e: (e.date, e.start_time or "", e.title))


def events_between(ctx: Context, start: date, end: date) -> list[Event]:
    """Só o que vai acontecer."""
    return [e for e in all_events(ctx.db, start, end) if not e.skipped]


def holidays_between(start: date, end: date) -> list[Holiday]:
    days = (start + timedelta(days=i) for i in range((end - start).days + 1))
    return [Holiday(date=day, name=name) for day in days if (name := holiday(day))]


def _nearest(row: EventRow, today: date) -> Event:
    """A próxima vez que acontece ou, se já acabou, a última."""
    if not row.weekly:
        return _occurrences(row, row.date, row.date)[0]
    start = max(today, row.date)
    coming = _occurrences(row, start, start + WEEK)
    if coming:
        return coming[0]
    last = row.until or row.date
    past = _occurrences(row, last - WEEK, last)
    return past[-1] if past else _occurrences(replace(row, until=None), row.date, row.date)[0]


def search_events(ctx: Context, words: Sequence[str], limit: int) -> list[Event]:
    """Um resultado por compromisso: os que vêm primeiro, depois os que já foram."""
    repo = AgendaRepository(ctx.db)
    found = [_nearest(row, ctx.today) for row in repo.search_own(words)]
    seen: set[str] = set()
    external = repo.external(ctx.today - PAST, ctx.today + AHEAD)
    # A repetição de um calendário assinado chega aberta, um evento por dia: fica o mais próximo.
    for event in sorted(external, key=lambda e: (e.date < ctx.today, abs(e.date - ctx.today))):
        text = plain(f"{event.title} {event.place or ''}")
        if event.title not in seen and all(word in text for word in words):
            seen.add(event.title)
            found.append(event)
    found.sort(key=lambda e: (e.date < ctx.today, abs(e.date - ctx.today), e.start_time or ""))
    return found[:limit]


def event_line(event: Event) -> str:
    """ "14:00 a 15:00 Dentista (Centro)"."""
    hours = f"{event.start_time} a {event.end_time}" if event.end_time else event.start_time
    return f"{hours or 'dia todo'} {event.title}" + (f" ({event.place})" if event.place else "")


def _dated_line(event: Event) -> str:
    owner = f"#{event.id}" if event.id else f"[{event.source}, só leitura]"
    weekly = ", toda semana" if event.weekly else ""
    weekly += ", mas neste dia NÃO tem" if event.skipped else ""
    return (
        f"{WEEKDAYS[event.date.weekday()]} {event.date:%d/%m} {event_line(event)}{weekly} {owner}"
    )


class AgendaModule(Module):
    name = "agenda"

    def __init__(
        self, calendars: Mapping[str, SecretStr] | None = None, fetch: feeds.Fetch = feeds.fetch
    ) -> None:
        self._calendars = dict(calendars or {})
        self._fetch = fetch

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def ai_context(self, ctx: Context) -> str | None:
        end = ctx.today + timedelta(days=7)
        lines = [_dated_line(e) for e in events_between(ctx, ctx.today, end)[:20]]
        lines += [
            f"{WEEKDAYS[h.date.weekday()]} {h.date:%d/%m} é feriado ({h.name})"
            for h in holidays_between(ctx.today, end)
        ]
        return "Agenda dos próximos 7 dias: " + "; ".join(lines) if lines else None

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, SkipArgs):
            return _dated_line(self._occurrence(ctx, args))
        if isinstance(args, EditArgs | IdArgs):
            row = self._get(ctx, args.id)
            return _dated_line(_occurrences(row, row.date, row.date)[0])
        return None

    @staticmethod
    def _get(ctx: Context, event_id: int) -> EventRow:
        row = AgendaRepository(ctx.db).find(event_id)
        if row is None:
            raise JarvisError(f"Compromisso #{event_id} não encontrado.")
        return row

    # --- Calendários assinados ---

    def sync(self, ctx: Context) -> None:
        """Busca cada calendário. Um que falha não atrapalha os outros nem apaga o que havia."""
        repo = AgendaRepository(ctx.db)
        with ctx.db.transaction():
            repo.keep_feeds(list(self._calendars))
        for name, url in self._calendars.items():
            try:
                body = self._fetch(url.get_secret_value())
                events = feeds.parse(name, body, ctx.today - PAST, ctx.today + AHEAD, ctx.tz)
            except JarvisError as exc:
                log.warning("Calendário %s: %s", name, exc.message)
                with ctx.db.transaction():
                    repo.feed_failed(name, exc.message)
                continue
            with ctx.db.transaction():
                repo.replace_feed(name, events, ctx.now)

    # --- Ações ---

    @action(
        "ver",
        "Mostra os compromissos da agenda a partir de um dia",
        args=ViewArgs,
        result=Agenda,
        needs_ok=False,
        reads=True,
    )
    def ver(self, ctx: Context, args: ViewArgs) -> Response[Agenda]:
        start = args.start or ctx.today
        end = start + timedelta(days=args.days - 1)
        events, holidays = all_events(ctx.db, start, end), holidays_between(start, end)
        text = "\n".join(
            [
                *(f"Feriado em {h.date:%d/%m}: {h.name}" for h in holidays),
                *(_dated_line(e) for e in events),
            ]
        )
        empty = f"Nada na agenda de {start:%d/%m} a {end:%d/%m}."
        data = Agenda(
            start=start,
            end=end,
            events=events,
            holidays=holidays,
            feeds=AgendaRepository(ctx.db).feeds(),
        )
        return Response.success(text or empty, data)

    @action(
        "criar",
        "Marca um compromisso na agenda: consulta, aula, reunião, encontro, viagem",
        args=CreateArgs,
        result=Event,
        text_arg="title",
        needs_ok=False,
    )
    def criar(self, ctx: Context, args: CreateArgs) -> Response[Event]:
        row = EventRow(
            0,
            args.title,
            args.date,
            args.start_time,
            args.end_time,
            args.place or None,
            args.weekly,
            args.until,
        )
        row = replace(row, id=AgendaRepository(ctx.db).save(row))
        event = _occurrences(row, row.date, row.date)[0]
        return Response.success(f"Na agenda: {_dated_line(event)}", event)

    @action(
        "editar",
        "Muda um compromisso da agenda",
        args=EditArgs,
        result=Event,
    )
    def editar(self, ctx: Context, args: EditArgs) -> Response[Event]:
        row = self._get(ctx, args.id)
        changes = args.model_dump(exclude_unset=True, exclude={"id"})
        if not changes:
            raise JarvisError("Nada para mudar. Mande o nome, o dia, a hora ou o lugar.")
        if any(changes.get(field, "") is None for field in ("title", "date", "weekly")):
            raise JarvisError("O nome e o dia não podem ficar vazios.")
        merged = {**vars(row), **changes}
        if "end_time" not in changes and (
            not merged["start_time"] or (merged["end_time"] or "99") <= merged["start_time"]
        ):
            merged["end_time"] = None  # mudou o começo para depois do fim antigo
        if not merged["weekly"]:
            merged["until"] = None
        try:
            CreateArgs.model_validate({k: v for k, v in merged.items() if k != "id"})
        except ValidationError as exc:
            message = str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
            raise JarvisError(message) from exc
        merged["place"] = merged["place"] or None
        row = EventRow(**merged)
        AgendaRepository(ctx.db).save(row)
        event = _occurrences(row, row.date, row.date)[0]
        return Response.success(f"Mudou para: {_dated_line(event)}", event)

    @action(
        "remover",
        "Apaga um compromisso da agenda. Um que se repete some de todas as semanas",
        args=IdArgs,
        result=Event,
        text_arg="id",
    )
    def remover(self, ctx: Context, args: IdArgs) -> Response[Event]:
        row = self._get(ctx, args.id)
        AgendaRepository(ctx.db).remove(row.id)
        event = _occurrences(row, row.date, row.date)[0]
        return Response.success(f"Saiu da agenda: {row.title}", event)

    def _occurrence(self, ctx: Context, args: SkipArgs) -> Event:
        row = self._get(ctx, args.id)
        if not row.weekly:
            raise JarvisError(f"{row.title} não se repete. Se não vai ter, apague o compromisso.")
        found = _occurrences(row, args.date, args.date)
        if not found:
            raise JarvisError(f"{row.title} não acontece em {args.date:%d/%m}.")
        return found[0]

    def _skip(self, ctx: Context, args: SkipArgs, skipped: bool) -> Response[Event]:
        event = self._occurrence(ctx, args)
        AgendaRepository(ctx.db).set_skip(args.id, args.date, skipped)
        verb = "Não tem" if skipped else "Voltou a ter"
        return Response.success(
            f"{verb} {event.title} em {args.date:%d/%m}. As outras semanas continuam iguais.",
            event.model_copy(update={"skipped": skipped}),
        )

    @action(
        "pular",
        "Diz que um compromisso semanal não vai acontecer num dia só: sem aula, feriado, cancelado",
        args=SkipArgs,
        result=Event,
    )
    def pular(self, ctx: Context, args: SkipArgs) -> Response[Event]:
        return self._skip(ctx, args, True)

    @action(
        "voltar",
        "Desfaz o pular: o compromisso semanal volta a acontecer naquele dia",
        args=SkipArgs,
        result=Event,
        for_ai=False,
    )
    def voltar(self, ctx: Context, args: SkipArgs) -> Response[Event]:
        return self._skip(ctx, args, False)

    @action(
        "atualizar",
        "Busca os calendários assinados agora",
        args=NoArgs,
        result=Agenda,
        needs_ok=False,
        for_ai=False,
    )
    def atualizar(self, ctx: Context, args: NoArgs) -> Response[Agenda]:
        self.sync(ctx)
        failed = [f.name for f in AgendaRepository(ctx.db).feeds() if f.error]
        data = self.ver(ctx, ViewArgs()).data
        assert data is not None
        if failed:
            return Response.success(f"Não consegui atualizar: {', '.join(failed)}.", data)
        return Response.success("Agenda atualizada.", data)
