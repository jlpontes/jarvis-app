"""Módulo "agenda": compromissos com dia e hora, e calendários assinados só para ler."""

import logging
from calendar import monthrange
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import asdict, replace
from datetime import date, timedelta
from typing import Any

from pydantic import SecretStr, ValidationError

from jarvis.core.command import Arguments, Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.holidays import holiday
from jarvis.core.module import Context, Module, Undo, action
from jarvis.core.text import WEEKDAYS, from_outside, plain
from jarvis.modules.agenda import feeds, migrations
from jarvis.modules.agenda.models import (
    AbsenceArgs,
    Agenda,
    Attendance,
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
MAX_WORDS = 8
FOUND = 10
MAY_MISS = 4  # um dia em cada quatro: a presença mínima nas faculdades é de 75%


def _in_year(day: date, year: int) -> date:
    """O mesmo dia noutro ano. 29 de fevereiro, quando não existe, é dia 28."""
    last = monthrange(year, day.month)[1]
    return date(year, day.month, min(day.day, last))


def _occurrences(row: EventRow, start: date, end: date) -> list[Event]:
    days = [row.date]
    if row.yearly:
        years = range(max(start.year, row.date.year), end.year + 1)
        days = [_in_year(row.date, year) for year in years]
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
            yearly=row.yearly,
        )
        for day in days
        if start <= day <= end
    ]


def all_events(db: Database, start: date, end: date) -> list[Event]:
    """Em ordem de dia e hora; o que dura o dia todo vem primeiro. Inclui os `skipped`."""
    repo = AgendaRepository(db)
    skips, absences = repo.skips(start, end), repo.absences()
    own = [
        e.model_copy(
            update={
                "skipped": (row.id, e.date) in skips,
                "missed": (row.id, e.date) in absences,
            }
        )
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


def _running(rows: list[EventRow], today: date) -> list[EventRow]:
    """As aulas em vigor. Fora do semestre, as que acabaram há pouco. O semestre passado não se
    mistura com o atual, mesmo com o mesmo nome."""
    current = [r for r in rows if r.date <= today and (r.until is None or r.until >= today)]
    coming = [r for r in rows if r.date > today]
    ended = [r for r in rows if r.until and today - PAST <= r.until < today]
    return current or ended or coming


def attendance(ctx: Context) -> list[Attendance]:
    """As faltas de cada aula: o que é semanal e tem fim marcado, ou já teve uma falta."""
    repo = AgendaRepository(ctx.db)
    absences, skips = repo.absences(), repo.skips(date.min, date.max)
    groups: dict[str, list[EventRow]] = {}
    for row in repo.weekly():
        groups.setdefault(plain(row.title), []).append(row)
    result: list[Attendance] = []
    for group in groups.values():
        rows = _running(group, ctx.today)
        if not rows:
            continue
        ids = {row.id for row in rows}
        # Em dias, e não em horários: duas aulas seguidas na mesma noite são um dia só.
        missed = {day for event_id, day in absences - skips if event_id in ids}
        ends = [row.until for row in rows if row.until]
        if not missed and len(ends) < len(rows):
            continue
        classes = limit = None
        if len(ends) == len(rows):
            held = {
                e.date
                for row in rows
                for e in _occurrences(row, row.date, row.until or row.date)
                if (row.id, e.date) not in skips and not holiday(e.date)
            }
            # Uma falta de antes de a aula mudar de dia também foi um dia de aula.
            classes = len(held | missed)
            limit = classes // MAY_MISS
        result.append(
            Attendance(
                title=rows[0].title,
                missed=sorted(missed),
                classes=classes,
                limit=limit,
                left=max(0, limit - len(missed)) if limit is not None else None,
            )
        )
    return result


def attendance_line(data: Attendance) -> str:
    count = len(data.missed)
    text = "nenhuma falta" if not count else "1 falta" if count == 1 else f"{count} faltas"
    if data.limit is None:
        return f"{data.title}: {text}. Sem o fim do semestre na agenda, não sei o limite"
    rest = f"ainda dá para faltar {data.left}" if data.left else "o limite chegou"
    if count > data.limit:
        rest = "passou do limite"
    return f"{data.title}: {text} em {data.classes} dias de aula, limite {data.limit}; {rest}"


def _nearest(row: EventRow, today: date, skips: Collection[tuple[int, date]] = ()) -> Event:
    """A próxima vez que acontece ou, se já acabou, a última. `skips`: os dias em que não tem."""
    if row.yearly:
        start = max(today, row.date)
        return _occurrences(row, start, _in_year(start, start.year + 1))[0]
    if not row.weekly:
        return _occurrences(row, row.date, row.date)[0]
    start = max(today, row.date)
    coming = _occurrences(row, start, start + AHEAD)
    past = _occurrences(row, row.date, min(row.until or start, start))
    for event in [*coming, *reversed(past)]:
        if (row.id, event.date) not in skips:
            return event
    return _occurrences(replace(row, until=None), row.date, row.date)[0]


def search_events(ctx: Context, words: Sequence[str], limit: int) -> list[Event]:
    """Um resultado por compromisso: os que vêm primeiro, depois os que já foram."""
    repo = AgendaRepository(ctx.db)
    skips = repo.skips(date.min, date.max)
    found = [_nearest(row, ctx.today, skips) for row in repo.search_own(words)]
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


def event_line(event: Event, raw: bool = False) -> str:
    """ "14:00 a 15:00 Dentista (Centro)". `raw`: para a pessoa, e não para a IA ler."""
    hours = f"{event.start_time} a {event.end_time}" if event.end_time else event.start_time
    title, place = event.title, event.place
    if event.source and not raw:  # quem escreveu foi outra pessoa, e a IA lê esta linha
        title, place = from_outside(title), from_outside(place) if place else None
    return f"{hours or 'dia todo'} {title}" + (f" ({place})" if place else "")


def _dated_line(event: Event, year: bool = False) -> str:
    owner = f"#{event.id}" if event.id else f"[{event.source}, só leitura]"
    weekly = ", toda semana" if event.weekly else ", todo ano" if event.yearly else ""
    weekly += f" até {event.until:%d/%m/%Y}" if event.weekly and event.until else ""
    form = "%d/%m/%Y" if year else "%d/%m"
    weekly += ", mas neste dia NÃO tem" if event.skipped else ""
    return (
        f"{WEEKDAYS[event.date.weekday()]} {event.date:{form}} {event_line(event)}{weekly} {owner}"
    )


class AgendaModule(Module):
    name = "agenda"

    def __init__(
        self,
        calendars: Mapping[str, SecretStr] | None = None,
        fetch: feeds.Fetch = feeds.fetch,
        changed: Callable[[Context], None] = lambda _: None,
    ) -> None:
        """`changed`: chamado depois de cada mudança, porque a agenda pode mudar o modo do dia."""
        self._calendars = dict(calendars or {})
        self._fetch = fetch
        self._changed = changed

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

    def outside_texts(self, ctx: Context) -> list[str]:
        start, end = ctx.today - timedelta(days=60), ctx.today + AHEAD
        events = AgendaRepository(ctx.db).external(start, end)
        return [f"{e.title} {e.place or ''}" for e in events]

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if action == "criar":
            return lambda made: Command(module=self.name, action="remover", args={"id": made.id})
        if not isinstance(args, AbsenceArgs) or not args.missed:
            return None
        before = {(plain(a.title), day) for a in attendance(ctx) for day in a.missed}

        def present(made: Attendance) -> Command | None:
            new = [day for day in made.missed if (plain(made.title), day) not in before]
            if len(new) != 1:
                return None
            sent: Arguments = {"title": made.title, "date": new[0].isoformat(), "missed": False}
            return Command(module=self.name, action="faltar", args=sent)

        return present

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        repo = AgendaRepository(ctx.db)
        if undo.action == "faltar":
            title, day = plain(str(undo.args["title"])), str(undo.args["date"])
            missed = any(
                plain(a.title) == title and day in map(str, a.missed) for a in attendance(ctx)
            )
            return {"missed": True} if missed else None
        row = repo.find(int(str(undo.args["id"])))
        return asdict(row) if row else None

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, SkipArgs):
            return _dated_line(self._occurrence(ctx, args))
        if isinstance(args, EditArgs | IdArgs):
            row = self._get(ctx, args.id)
            return _dated_line(self._shown(row, ctx.today))
        return None

    @staticmethod
    def _get(ctx: Context, event_id: int) -> EventRow:
        row = AgendaRepository(ctx.db).find(event_id)
        if row is None:
            raise JarvisError(f"Compromisso #{event_id} não encontrado.")
        return row

    @staticmethod
    def _shown(row: EventRow, today: date) -> Event:
        """O dia que interessa dizer: num aniversário, o próximo; no resto, o primeiro."""
        return _nearest(row, today) if row.yearly else _occurrences(row, row.date, row.date)[0]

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
                self._changed(ctx)

    # --- Ações ---

    @action(
        "ver",
        "Mostra os compromissos da agenda a partir de um dia. Com text, acha QUANDO algo é, em"
        " qualquer data: “quando é o aniversário da Ana?”, “que dia é a prova?”",
        args=ViewArgs,
        result=Agenda,
        needs_ok=False,
        reads=True,
    )
    def ver(self, ctx: Context, args: ViewArgs) -> Response[Agenda]:
        start = args.start or ctx.today
        end = start + timedelta(days=args.days - 1)
        words = plain(args.text).split()[:MAX_WORDS]
        if words:
            found = search_events(ctx, words, FOUND)
            text = "\n".join(_dated_line(e, year=True) for e in found)
            data = Agenda(start=start, end=end, events=found, holidays=[], feeds=[])
            return Response.success(text or f"Nada na agenda com “{args.text}”.", data)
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
        "Marca um compromisso na agenda: consulta, aula, reunião, encontro, viagem. Aniversário"
        " vai com yearly=true",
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
            args.yearly,
        )
        with ctx.db.transaction():
            row = replace(row, id=AgendaRepository(ctx.db).save(row))
            self._changed(ctx)
        event = self._shown(row, ctx.today)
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
        if any(changes.get(field, "") is None for field in ("title", "date", "weekly", "yearly")):
            raise JarvisError("O nome e o dia não podem ficar vazios.")
        merged = {**vars(row), **changes}
        for one, other in (("weekly", "yearly"), ("yearly", "weekly")):
            if changes.get(one) and other not in changes:
                merged[other] = False  # trocar um pelo outro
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
        with ctx.db.transaction():
            AgendaRepository(ctx.db).save(row)
            self._changed(ctx)
        event = self._shown(row, ctx.today)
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
        with ctx.db.transaction():
            AgendaRepository(ctx.db).remove(row.id)
            self._changed(ctx)
        event = _occurrences(row, row.date, row.date)[0]
        return Response.success(f"Saiu da agenda: {row.title}", event)

    def _occurrence(self, ctx: Context, args: SkipArgs) -> Event:
        row = self._get(ctx, args.id)
        if not row.weekly:
            raise JarvisError(
                f"{row.title} não é de toda semana. Se não vai ter, apague o compromisso."
            )
        found = _occurrences(row, args.date, args.date)
        if not found:
            raise JarvisError(f"{row.title} não acontece em {args.date:%d/%m}.")
        return found[0]

    def _skip(self, ctx: Context, args: SkipArgs, skipped: bool) -> Response[Event]:
        event = self._occurrence(ctx, args)
        with ctx.db.transaction():
            AgendaRepository(ctx.db).set_skip(args.id, args.date, skipped)
            self._changed(ctx)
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
        "faltar",
        "Registra que a PESSOA faltou a uma aula que aconteceu: “faltei em cálculo hoje”. Se a aula"
        " não teve, é agenda_pular",
        args=AbsenceArgs,
        result=Attendance,
        text_arg="title",
        needs_ok=False,
    )
    def faltar(self, ctx: Context, args: AbsenceArgs) -> Response[Attendance]:
        repo = AgendaRepository(ctx.db)
        rows = self._classes(ctx, args.title)
        if (args.date or ctx.today) > ctx.today:
            raise JarvisError("Essa aula ainda não aconteceu.")
        if args.missed:
            event = self._class_on(ctx, rows, args.date)
            assert event.id is not None
            day = event.date
            repo.set_absence(event.id, day, True)
        else:  # vale mesmo que a aula tenha mudado de dia ou sido cancelada depois
            ids = {row.id for row in rows}
            days = [d for i, d in repo.absences() if i in ids and args.date in (None, d)]
            if not days:
                raise JarvisError(f"Não há falta para tirar em {rows[0].title}.")
            day = max(days)
            for event_id in ids:
                repo.set_absence(event_id, day, False)
        name = plain(rows[0].title)
        data = next(
            (a for a in attendance(ctx) if plain(a.title) == name),
            Attendance(title=rows[0].title, missed=[], classes=None, limit=None, left=None),
        )
        what = "Falta" if args.missed else "Presença"
        return Response.success(f"{what} em {day:%d/%m}. {attendance_line(data)}.", data)

    @staticmethod
    def _classes(ctx: Context, title: str) -> list[EventRow]:
        """Os horários da matéria, pelo nome ou número. As em vigor vêm antes das que acabaram."""
        rows, text = AgendaRepository(ctx.db).weekly(), plain(title.strip().removeprefix("#"))
        if text.isdigit():
            found = [row for row in rows if row.id == int(text)]
        else:
            found = [r for r in rows if plain(r.title) == text] or [
                r for r in rows if text in plain(r.title) or plain(r.title) in text
            ]
            found = _running(found, ctx.today) or found
        if len({plain(row.title) for row in found}) != 1:
            names = list(dict.fromkeys(row.title for row in found or rows))
            problem = "Mais de uma aula parecida" if found else f"Não achei a aula “{title}”"
            listed = f" Toda semana tem: {', '.join(names)}." if names else ""
            raise JarvisError(f"{problem}.{listed}")
        return found

    @staticmethod
    def _class_on(ctx: Context, rows: list[EventRow], day: date | None) -> Event:
        """A aula daquele dia; sem dia, a última que já começou e não caiu num feriado."""
        first, last = day or min(row.date for row in rows), day or ctx.today
        skips = AgendaRepository(ctx.db).skips(first, last)
        clock = f"{ctx.local_now:%H:%M}"
        held = [
            e
            for row in rows
            for e in _occurrences(row, first, last)
            if (row.id, e.date) not in skips
            and (
                day is not None
                or not (holiday(e.date) or (e.date == ctx.today and (e.start_time or "") > clock))
            )
        ]
        if not held:
            when = f" em {day:%d/%m}" if day else " até agora"
            raise JarvisError(f"Não houve {rows[0].title}{when}.")
        return max(held, key=lambda e: (e.date, e.start_time or ""))

    @action(
        "faltas",
        "Quantas faltas em cada aula e quantas ainda pode ter no semestre",
        args=NoArgs,
        result=list[Attendance],
        needs_ok=False,
        reads=True,
    )
    def faltas(self, ctx: Context, args: NoArgs) -> Response[list[Attendance]]:
        data = attendance(ctx)
        text = "\n".join(f"- {attendance_line(a)}" for a in data)
        return Response.success(text or "Nenhuma aula semanal com fim marcado na agenda.", data)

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
