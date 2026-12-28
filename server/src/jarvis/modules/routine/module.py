"""Módulo "rotina": o modo de cada dia, os hábitos que ele pede e o que já foi feito."""

from collections.abc import Iterable, Iterator
from datetime import date, datetime, time, timedelta
from typing import Any

from jarvis.core.command import Arguments, Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.core.text import WEEKDAYS, plain
from jarvis.modules.agenda.models import Event
from jarvis.modules.agenda.module import event_line, events_between
from jarvis.modules.routine import migrations
from jarvis.modules.routine.models import (
    CheckinArgs,
    ChooseModeArgs,
    CorrectArgs,
    DayArgs,
    DayItem,
    DayPlan,
    DayRangeArgs,
    GoalArgs,
    Habit,
    HabitIdArgs,
    HolidayModeArgs,
    ItemIn,
    Level,
    LinkAgendaArgs,
    Mode,
    ModeIdArgs,
    ModeItem,
    NewHabitArgs,
    NoArgs,
    NorthArgs,
    RemindArgs,
    RoutineConfig,
    Rule,
    RuleIdArgs,
    SaveHabitArgs,
    SaveModeArgs,
    SaveRuleArgs,
    TakeBackArgs,
    Unit,
    Week,
)
from jarvis.modules.routine.plan import KEPT, Planner, day_plan, week
from jarvis.modules.routine.repository import Checkin, RoutineRepository

MAX_RANGE = timedelta(days=92)
APPROVED_LATE = 3  # dias
REMIND_FOR = timedelta(hours=2)  # o Mac pode ter dormido; depois disso, o aviso só incomoda


def pick[T: (Habit, Mode)](options: Iterable[T], text: str, kind: str) -> T:
    """Acha pelo nome, sem ligar para acento, ou por "#id"."""
    options = list(options)
    wanted = plain(text).strip()
    if wanted.removeprefix("#").isdigit():
        found = [o for o in options if o.id == int(wanted.removeprefix("#"))]
    else:
        found = [o for o in options if plain(o.name) == wanted] or [
            o for o in options if wanted in plain(o.name) or plain(o.name) in wanted
        ]
    if len(found) == 1:
        return found[0]
    names = ", ".join(
        f"{o.name} ({o.note})" if isinstance(o, Habit) and o.note else o.name for o in options
    )
    if not names:
        raise JarvisError("Nenhum hábito ainda. Crie o primeiro em Rotina → Ajustes.")
    raise JarvisError(f'Não achei {kind} "{text}". Os que existem: {names}.')


# O que se diz → o modo que vem de fábrica. Um modo da pessoa com esse nome vale mais.
_ALIKE = {"ferias": "viagem", "de ferias": "viagem"}


def pick_mode(modes: Iterable[Mode], text: str) -> Mode:
    modes = list(modes)
    alike = _ALIKE.get(plain(text).strip())
    names = [plain(mode.name) for mode in modes]
    if alike in names and not any("ferias" in name for name in names):
        return modes[names.index(alike)]
    return pick(modes, text, "o modo")


def _amount_text(amount: int, unit: Unit | None) -> str:
    if unit is Unit.minutes:
        return f"{amount} min"
    if unit is Unit.pages:
        return "1 página" if amount == 1 else f"{amount} páginas"
    return "feito" if amount else "não feito"


def _state_text(item: DayItem) -> str:
    if item.unit is None:
        return ""
    weekly = f", {item.week_count} de {item.weekly_target} na semana" if item.weekly_target else ""
    if item.level in KEPT:
        done = _amount_text(item.amount, item.unit)
        return f": {done if item.level is Level.full else f'mínimo mantido, {done}'}{weekly}"
    if item.optional:
        return f": meta da semana já cumprida{weekly}"
    goal = ""
    if item.target is not None and item.unit is not Unit.check:
        goal = f", meta {_amount_text(item.target, item.unit)}"
        if item.min_target:
            goal += f" (mínimo {item.min_target})"
    started = f" ({_amount_text(item.amount, item.unit)} até agora)" if item.amount else ""
    return f": em aberto{started}{goal}{weekly}"


def _day_text(plan: DayPlan, events: Iterable[Event]) -> str:
    label = f" ({plan.mode_label})" if plan.mode_label else ""
    head = f"{WEEKDAYS[plan.date.weekday()]}, {plan.date:%d/%m}, modo {plan.mode_name}{label}."
    lines = [head[0].upper() + head[1:]]
    if not plan.items:
        lines.append("Este modo ainda está vazio: preencha em Rotina → Ajustes.")
    for item in plan.items:
        clock = f"{item.start_time}{f' às {item.end_time}' if item.end_time else ''} "
        note = f" [{item.note}]" if item.note else ""
        lines.append(f"- {clock if item.start_time else ''}{item.title}{note}{_state_text(item)}")
    lines += [f"- Na agenda: {event_line(event)}" for event in events]
    return "\n".join(lines)


def _week_text(data: Week) -> str:
    lines = [f"Semana de {data.start:%d/%m}:"]
    for habit in data.habits:
        goal = f" de {habit.weekly_target}" if habit.weekly_target else ""
        lines.append(f"- {habit.name}: {habit.count}{goal} {'dia' if habit.count == 1 else 'dias'}")
    lines.append("Modos: " + ", ".join(f"{d.date:%d/%m} {d.mode_name}" for d in data.days) + ".")
    north = data.north
    if north.text or north.total_minutes:
        goal = f" ({north.text})" if north.text else ""
        lines.append(
            f"Norte{goal}: {_hours(north.week_minutes)} na semana,"
            f" {_hours(north.month_minutes)} no mês, {_hours(north.total_minutes)} no total."
        )
    return "\n".join(lines)


def _hours(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02}" if minutes % 60 else f"{minutes // 60}h"


def _span_text(start: date, end: date, ctx: Context) -> str:
    if start != end:
        return f"De {start:%d/%m} a {end:%d/%m}"
    return "Hoje" if start == ctx.today else f"{start:%d/%m}"


def _range(ctx: Context, args: DayRangeArgs) -> list[date]:
    start = args.date or ctx.today
    end = args.until or start
    if end < start:
        raise JarvisError("O último dia precisa ser depois do primeiro.")
    if end - start > MAX_RANGE:
        raise JarvisError("São dias demais: para um período longo, use o semestre nos Ajustes.")
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


class RoutineModule(Module):
    name = "rotina"

    def ai_context(self, ctx: Context) -> str | None:
        habits = ", ".join(
            f"{h.name} ({h.note})" if h.note else h.name for h in RoutineRepository(ctx.db).habits()
        )
        return f"Hábitos da rotina: {habits}" if habits else None

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        repo = RoutineRepository(ctx.db)
        if isinstance(args, CheckinArgs):
            habit, day = pick(repo.habits(), args.habit, "o hábito"), args.date or ctx.today
            before = Planner(repo, day, day).amount(day, habit.id)

            def take_back(_: DayPlan) -> Command | None:
                after = Planner(repo, day, day).amount(day, habit.id)
                if after == before:
                    return None
                sent: Arguments = {
                    "habit_id": habit.id,
                    "date": day.isoformat(),
                    "before": before,
                    "after": after,
                }
                return Command(module=self.name, action="desfazer_registro", args=sent)

            return take_back
        if isinstance(args, ChooseModeArgs):
            days = _range(ctx, args)
            chosen = repo.chosen(days[0], days[-1])
            span: Arguments = {"date": days[0].isoformat(), "until": days[-1].isoformat()}
            if not chosen:
                return lambda _: Command(module=self.name, action="modo_automatico", args=span)
            if len(chosen) == len(days) and len(modes := set(chosen.values())) == 1:
                old: Arguments = {**span, "mode": f"#{modes.pop()}"}
                return lambda _: Command(module=self.name, action="modo", args=old)
        return None

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        repo = RoutineRepository(ctx.db)
        first = date.fromisoformat(str(undo.args["date"]))
        if undo.action == "desfazer_registro":
            habit_id = int(str(undo.args["habit_id"]))
            return {"amount": Planner(repo, first, first).amount(first, habit_id)}
        chosen = repo.chosen(first, date.fromisoformat(str(undo.args["until"])))
        return {day.isoformat(): mode for day, mode in sorted(chosen.items())}

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, CorrectArgs | CheckinArgs):
            repo, day = RoutineRepository(ctx.db), args.date or ctx.today
            habit = pick(repo.habits(), args.habit, "o hábito")
            amount = Planner(repo, day, day).amount(day, habit.id)
            return f"{habit.name} em {day:%d/%m}: {_amount_text(amount, habit.unit)}"
        if isinstance(args, RemindArgs):
            habit = pick(RoutineRepository(ctx.db).habits(), args.habit, "o hábito")
            now = f"lembro às {habit.remind_at}" if habit.remind_at else "sem aviso"
            return f"{habit.name}: {now}"
        if isinstance(args, NewHabitArgs):
            for habit in RoutineRepository(ctx.db).habits():
                if plain(habit.name) == plain(args.name):
                    raise JarvisError(f"{habit.name} já existe. Para a meta, use rotina_meta.")
            if args.unit not in (None, Unit.check) and args.amount is None:
                raise JarvisError("Falta a meta: quantos minutos ou páginas por dia?")
            return f"{args.name}: ainda não está na rotina"
        if isinstance(args, GoalArgs):
            repo = RoutineRepository(ctx.db)
            habit = pick(repo.habits(), args.habit, "o hábito")
            goal = self._usual_goal(repo.modes(), habit)
            if args.amount is not None and (habit.unit is Unit.check or goal is None):
                self._set_goal(repo, habit, args.amount)  # explica por que não dá
            day = f"{_amount_text(goal, habit.unit)} por dia" if goal and args.amount else None
            week = f"{habit.weekly_target}x por semana" if habit.weekly_target else None
            return f"{habit.name}: {', '.join(filter(None, [day, week])) or 'sem meta'}"
        return None

    def pin(self, ctx: Context, args: Any, sent: dict[str, Any]) -> dict[str, Any]:
        """Um hábito criado depois do pedido não pode tomar o lugar do que está no cartão."""
        if isinstance(args, CheckinArgs | CorrectArgs | RemindArgs | GoalArgs):
            habit = pick(RoutineRepository(ctx.db).habits(), args.habit, "o hábito")
            return {**sent, "habit": f"#{habit.id}"}
        return sent

    # --- Consultar ---

    @action(
        "dia",
        "A rotina de um dia: modo, horários, hábitos feitos e em aberto",
        args=DayArgs,
        result=DayPlan,
        needs_ok=False,
        reads=True,
    )
    def dia(self, ctx: Context, args: DayArgs) -> Response[DayPlan]:
        plan = day_plan(ctx, args.date or ctx.today)
        return Response.success(_day_text(plan, events_between(ctx, plan.date, plan.date)), plan)

    @action(
        "semana",
        "Os hábitos da semana, o modo de cada dia e as horas investidas no Norte (a meta de vida)",
        args=DayArgs,
        result=Week,
        needs_ok=False,
        reads=True,
    )
    def semana(self, ctx: Context, args: DayArgs) -> Response[Week]:
        data = week(ctx, args.date or ctx.today)
        return Response.success(_week_text(data), data)

    # --- Registrar ---

    def _put(self, ctx: Context, habit: Habit, day: date, amount: int) -> Response[DayPlan]:
        repo = RoutineRepository(ctx.db)
        target, minimum = Planner(repo, day, day).goal(day, habit.id)
        repo.put_checkin(Checkin(habit.id, day, amount, target, minimum), ctx.now)
        plan = day_plan(ctx, day)
        item = next((i for i in plan.items if i.habit_id == habit.id), None)
        state = _state_text(item) if item else ": sem registro"
        return Response.success(f"{habit.name}{state}.", plan)

    @action(
        "registrar",
        "Registra que a pessoa fez um hábito da rotina (treino, estudo, suplementos, leitura...)",
        args=CheckinArgs,
        result=DayPlan,
        text_arg="habit",
        needs_ok=False,
    )
    def registrar(self, ctx: Context, args: CheckinArgs) -> Response[DayPlan]:
        """Soma ao que já havia no dia. Sem quantidade, completa a meta (ou o mínimo)."""
        day = args.date or ctx.today
        if day > ctx.today:
            raise JarvisError("Esse dia ainda não chegou.")
        with ctx.db.transaction():
            repo = RoutineRepository(ctx.db)
            habit = pick(repo.habits(), args.habit, "o hábito")
            planner = Planner(repo, day, day)
            done = planner.amount(day, habit.id)
            if habit.unit is Unit.check:
                return self._put(ctx, habit, day, 1)
            if args.amount is not None:
                return self._put(ctx, habit, day, min(done + args.amount, 1440))
            target, minimum = planner.goal(day, habit.id)
            goal = (minimum or target) if args.minimum else target
            if goal is None:
                unit = "minutos" if habit.unit is Unit.minutes else "páginas"
                raise JarvisError(
                    f"O modo desse dia não tem meta para {habit.name}: diga quantos(as) {unit}."
                )
            return self._put(ctx, habit, day, max(done, goal))

    @action(
        "corrigir",
        "Corrige ou apaga (0) o que foi registrado num hábito em um dia",
        args=CorrectArgs,
        result=DayPlan,
    )
    def corrigir(self, ctx: Context, args: CorrectArgs) -> Response[DayPlan]:
        day = args.date or ctx.today
        if day > ctx.today:
            raise JarvisError("Esse dia ainda não chegou.")
        with ctx.db.transaction():
            habit = pick(RoutineRepository(ctx.db).habits(), args.habit, "o hábito")
            amount = min(args.amount, 1) if habit.unit is Unit.check else args.amount
            return self._put(ctx, habit, day, amount)

    @action(
        "desfazer_registro",
        "Volta um hábito ao que estava antes de um registro, se nada mudou depois",
        args=TakeBackArgs,
        result=DayPlan,
        for_ai=False,
    )
    def desfazer_registro(self, ctx: Context, args: TakeBackArgs) -> Response[DayPlan]:
        with ctx.db.transaction():
            repo = RoutineRepository(ctx.db)
            habit = pick(repo.habits(), f"#{args.habit_id}", "o hábito")
            if Planner(repo, args.date, args.date).amount(args.date, habit.id) != args.after:
                raise JarvisError(f"{habit.name} mudou depois disso. Corrija em Rotina.")
            return self._put(ctx, habit, args.date, args.before)

    # --- Modo do dia ---

    def agenda_changed(self, ctx: Context) -> None:
        """Um compromisso pode mudar o modo de hoje. Num pedido aprovado depois da meia-noite,
        "hoje" é o dia do pedido, e o registro já está no dia seguinte."""
        self._refresh_goals(ctx, [ctx.today + timedelta(days=i) for i in range(APPROVED_LATE)])

    def _refresh_goals(self, ctx: Context, days: Iterable[date]) -> None:
        """Mudou o modo: o que já foi registrado passa a valer contra a meta nova."""
        repo, wanted = RoutineRepository(ctx.db), set(days)
        planner = Planner(repo, min(wanted), max(wanted))
        for old in repo.checkins(min(wanted), max(wanted)):
            if old.date in wanted:
                target, minimum = planner.goal(old.date, old.habit_id)
                new = Checkin(old.habit_id, old.date, old.amount, target, minimum)
                repo.put_checkin(new, ctx.now)

    @action(
        "modo",
        "Muda o modo do dia da pessoa (normal, aula, viagem, caótico...), hoje ou em outros dias",
        args=ChooseModeArgs,
        result=DayPlan,
        text_arg="mode",
        needs_ok=False,
    )
    def modo(self, ctx: Context, args: ChooseModeArgs) -> Response[DayPlan]:
        days = _range(ctx, args)
        with ctx.db.transaction():
            repo = RoutineRepository(ctx.db)
            mode = pick_mode(repo.modes(), args.mode)
            for day in days:
                repo.choose(day, mode.id)
            self._refresh_goals(ctx, days)
        text = f"{_span_text(days[0], days[-1], ctx)}: modo {mode.name}."
        return Response.success(text, day_plan(ctx, days[0]))

    @action(
        "modo_automatico",
        "Volta um ou mais dias para o modo da semana ou do semestre",
        args=DayRangeArgs,
        result=DayPlan,
        for_ai=False,
    )
    def modo_automatico(self, ctx: Context, args: DayRangeArgs) -> Response[DayPlan]:
        days = _range(ctx, args)
        with ctx.db.transaction():
            RoutineRepository(ctx.db).unchoose(days[0], days[-1])
            self._refresh_goals(ctx, days)
        plan = day_plan(ctx, days[0])
        text = f"{_span_text(days[0], days[-1], ctx)}: modo automático ({plan.mode_name})."
        return Response.success(text, plan)

    # --- Ajustes (só na tela) ---

    def _config(self, ctx: Context, message: str) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        data = RoutineConfig(
            north=repo.north(),
            modes=repo.modes(),
            habits=repo.habits(),
            rules=repo.rules(),
            links=repo.links(),
            holiday_mode_id=repo.holiday_mode(),
        )
        return Response.success(message, data)

    @action(
        "configuracao",
        "Modos, hábitos, semana e Norte, como estão nos Ajustes",
        args=NoArgs,
        result=RoutineConfig,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def configuracao(self, ctx: Context, args: NoArgs) -> Response[RoutineConfig]:
        return self._config(ctx, "Ajustes da rotina.")

    @action(
        "norte",
        "Define a frase do Norte: a meta que dá sentido à rotina",
        args=NorthArgs,
        result=RoutineConfig,
        text_arg="text",
        for_ai=False,
    )
    def norte(self, ctx: Context, args: NorthArgs) -> Response[RoutineConfig]:
        RoutineRepository(ctx.db).set_north(args.text)
        return self._config(ctx, "Norte salvo." if args.text else "Norte apagado.")

    @action(
        "salvar_habito",
        "Cria ou muda um hábito",
        args=SaveHabitArgs,
        result=RoutineConfig,
        text_arg="name",
        for_ai=False,
    )
    def salvar_habito(self, ctx: Context, args: SaveHabitArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        with ctx.db.transaction():
            habits = {h.id: h for h in repo.habits()}
            habit_id = args.id
            if habit_id is not None and habit_id not in habits:
                raise JarvisError(f"Hábito #{habit_id} não encontrado.")
            if any(plain(h.name) == plain(args.name) and h.id != habit_id for h in habits.values()):
                raise JarvisError(f'Já existe um hábito chamado "{args.name}".')
            if habit_id is None:  # recriar um hábito arquivado traz o histórico de volta
                habit_id = repo.archived_habit(args.name, args.unit)
            elif habits[habit_id].unit is not args.unit:
                in_use = any(i.habit_id == habit_id for m in repo.modes() for i in m.items)
                if in_use or repo.has_checkins(habit_id):
                    raise JarvisError(
                        "Este hábito já está em uso e a medida não pode mudar. Crie outro hábito."
                    )
            saved = repo.save_habit(
                habit_id,
                Habit(
                    id=habit_id or 0,
                    name=args.name,
                    unit=args.unit,
                    note=args.note,
                    weekly_target=args.weekly_target,
                    north=args.north,
                    remind_at=args.remind_at,
                ),
            )
            repo.remind(saved, args.remind_at, ctx.now)
        return self._config(ctx, f"Hábito salvo: {args.name}.")

    @action(
        "lembrar",
        "Liga, muda ou tira o aviso diário de um hábito da rotina: “me lembra dos suplementos todo"
        " dia às 8h”. Só avisa nos dias em que ele está no plano e ainda não foi feito",
        args=RemindArgs,
        result=RoutineConfig,
    )
    def lembrar(self, ctx: Context, args: RemindArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        habit = pick(repo.habits(), args.habit, "o hábito")
        repo.remind(habit.id, args.time, ctx.now)
        if args.time is None:
            return self._config(ctx, f"Não lembro mais de {habit.name}.")
        return self._config(ctx, f"Lembro de {habit.name} às {args.time}, se ainda faltar.")

    @action(
        "meta",
        "Muda a meta de um hábito que já existe: quanto por dia e quantas vezes por semana. “Quero"
        " ler 20 páginas por dia”, “academia 4x por semana”",
        args=GoalArgs,
        result=RoutineConfig,
    )
    def meta(self, ctx: Context, args: GoalArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        with ctx.db.transaction():
            habit = pick(repo.habits(), args.habit, "o hábito")
            if args.per_week is not None:
                repo.save_habit(habit.id, habit.model_copy(update={"weekly_target": args.per_week}))
            if args.amount is not None:
                self._set_goal(repo, habit, args.amount)
                self._refresh_goals(ctx, [ctx.today])
        parts = [_amount_text(args.amount, habit.unit) + " por dia"] if args.amount else []
        parts += [f"{args.per_week}x por semana"] if args.per_week else []
        return self._config(ctx, f"{habit.name}: {', '.join(parts)}.")

    @action(
        "novo_habito",
        "Cria um hábito que ainda NÃO está na rotina, já no modo de todo dia: “quero começar a"
        " correr 2x por semana”, “quero meditar 10 minutos por dia”",
        args=NewHabitArgs,
        result=RoutineConfig,
    )
    def novo_habito(self, ctx: Context, args: NewHabitArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        name, unit = args.name[0].upper() + args.name[1:], args.unit or Unit.check
        with ctx.db.transaction():
            self.salvar_habito(
                ctx, SaveHabitArgs(name=name, unit=unit, weekly_target=args.per_week)
            )
            habit = next(h for h in repo.habits() if plain(h.name) == plain(name))
            mode = next(m for m in repo.modes() if m.is_default)
            if all(item.habit_id != habit.id for item in mode.items):
                new = ItemIn(habit_id=habit.id, target=args.amount)
                items = [*map(self._as_sent, mode.items), new]
                items = self._checked(items, {h.id: h for h in repo.habits()})
                repo.save_mode(mode.id, mode.name, items)
                self._refresh_goals(ctx, [ctx.today])
        parts = [_amount_text(args.amount, unit) + " por dia"] if args.amount else []
        parts += [f"{args.per_week}x por semana"] if args.per_week else []
        goal = f" ({', '.join(parts)})" if parts else ""
        return self._config(ctx, f"Hábito novo no modo {mode.name}: {name}{goal}.")

    @staticmethod
    def _as_sent(item: ModeItem) -> ItemIn:
        sent = ItemIn.model_construct(**item.model_dump())
        if item.habit_id is not None:
            sent.title = None
        return sent

    @staticmethod
    def _usual_goal(modes: list[Mode], habit: Habit) -> int | None:
        """A meta do modo padrão; se o hábito não está nele, a maior."""
        goals = [
            (mode.is_default, item.target)
            for mode in modes
            for item in mode.items
            if item.habit_id == habit.id and item.target
        ]
        return max(goals)[1] if goals else None

    def _set_goal(self, repo: RoutineRepository, habit: Habit, amount: int) -> None:
        """Troca a meta de sempre. Os modos em que ela é menor de propósito ficam como estão."""
        if habit.unit is Unit.check:
            raise JarvisError(f"{habit.name} é só feito ou não feito: não tem quantidade.")
        modes = repo.modes()
        usual = self._usual_goal(modes, habit)
        if usual is None:
            raise JarvisError(f"{habit.name} ainda não está em nenhum modo. Ponha em Ajustes.")
        for mode in modes:
            items: list[ItemIn] = []
            for old in mode.items:
                item = self._as_sent(old)
                if old.habit_id == habit.id and old.target == usual:
                    item.target = amount
                    item.min_target = min(old.min_target, amount) if old.min_target else None
                items.append(item)
            repo.save_mode(mode.id, mode.name, items)

    def notices(self, ctx: Context) -> Iterator[tuple[str, str, str]]:
        """Para o módulo de avisos: os hábitos com hora de lembrar que ainda não foram feitos."""
        reminders = RoutineRepository(ctx.db).reminders()
        if not reminders:
            return
        waiting = {i.habit_id: i for i in day_plan(ctx, ctx.today).items if i.level not in KEPT}
        for habit_id, clock, since in reminders:
            item = waiting.get(habit_id)
            at = datetime.combine(ctx.today, time.fromisoformat(clock), ctx.tz)
            if item is None or item.optional or not at <= ctx.now <= at + REMIND_FOR or since > at:
                continue
            timed = item.target and item.unit is not Unit.check
            goal = _amount_text(item.target or 0, item.unit) if timed else None
            more = " · ".join(filter(None, [goal, item.note]))
            key = f"habit:{habit_id}:{ctx.today.isoformat()}"
            yield key, f"Lembrete das {clock}", f"{item.title}{f' ({more})' if more else ''}"

    @action(
        "arquivar_habito",
        "Tira um hábito da rotina e guarda o histórico",
        args=HabitIdArgs,
        result=RoutineConfig,
        text_arg="id",
        for_ai=False,
    )
    def arquivar_habito(self, ctx: Context, args: HabitIdArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        with ctx.db.transaction():
            habit = next((h for h in repo.habits() if h.id == args.id), None)
            if habit is None:
                raise JarvisError(f"Hábito #{args.id} não encontrado.")
            repo.archive_habit(habit.id)
        return self._config(ctx, f"Hábito arquivado: {habit.name}. O histórico foi guardado.")

    @staticmethod
    def _checked(items: list[ItemIn], habits: dict[int, Habit]) -> list[ItemIn]:
        checked: list[ItemIn] = []
        seen: set[int] = set()
        for item in items:
            if item.habit_id is None:
                checked.append(item.model_copy(update={"target": None, "min_target": None}))
                continue
            habit = habits.get(item.habit_id)
            if habit is None:
                raise JarvisError(f"Hábito #{item.habit_id} não encontrado.")
            if habit.id in seen:
                raise JarvisError(f"{habit.name} aparece duas vezes neste modo.")
            seen.add(habit.id)
            if habit.unit is Unit.check:
                item = item.model_copy(update={"target": 1, "min_target": None})
            elif item.target is None:
                raise JarvisError(f"Falta a meta de {habit.name}.")
            checked.append(item)
        return checked

    @action(
        "salvar_modo",
        "Cria ou muda um modo do dia, com seus hábitos e compromissos",
        args=SaveModeArgs,
        result=RoutineConfig,
        for_ai=False,
    )
    def salvar_modo(self, ctx: Context, args: SaveModeArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        with ctx.db.transaction():
            modes = repo.modes()
            if args.id is not None and all(m.id != args.id for m in modes):
                raise JarvisError(f"Modo #{args.id} não encontrado.")
            if any(plain(m.name) == plain(args.name) and m.id != args.id for m in modes):
                raise JarvisError(f'Já existe um modo chamado "{args.name}".')
            items = self._checked(args.items, {h.id: h for h in repo.habits()})
            repo.save_mode(args.id, args.name, items)
            self._refresh_goals(ctx, [ctx.today])  # dias passados ficam como foram vividos
        return self._config(ctx, f"Modo salvo: {args.name}.")

    @action(
        "remover_modo",
        "Apaga um modo do dia",
        args=ModeIdArgs,
        result=RoutineConfig,
        text_arg="id",
        for_ai=False,
    )
    def remover_modo(self, ctx: Context, args: ModeIdArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        with ctx.db.transaction():
            mode = next((m for m in repo.modes() if m.id == args.id), None)
            if mode is None:
                raise JarvisError(f"Modo #{args.id} não encontrado.")
            if mode.is_default:
                raise JarvisError(f"{mode.name} é o modo padrão e não pode ser apagado.")
            repo.remove_mode(mode.id)
            self._refresh_goals(ctx, [ctx.today])
        return self._config(ctx, f"Modo apagado: {mode.name}.")

    @action(
        "salvar_regra",
        "Diz em que dias da semana um modo vale sozinho, sempre ou num período (semestre)",
        args=SaveRuleArgs,
        result=RoutineConfig,
        for_ai=False,
    )
    def salvar_regra(self, ctx: Context, args: SaveRuleArgs) -> Response[RoutineConfig]:
        repo = RoutineRepository(ctx.db)
        with ctx.db.transaction():
            if all(m.id != args.mode_id for m in repo.modes()):
                raise JarvisError(f"Modo #{args.mode_id} não encontrado.")
            if args.id is not None and all(r.id != args.id for r in repo.rules()):
                raise JarvisError(f"Regra #{args.id} não encontrada.")
            repo.save_rule(args.id, Rule.model_validate({**args.model_dump(), "id": args.id or 0}))
            self._refresh_goals(ctx, [ctx.today])
        return self._config(ctx, "Semana salva.")

    @action(
        "remover_regra",
        "Apaga uma regra da semana ou do semestre",
        args=RuleIdArgs,
        result=RoutineConfig,
        text_arg="id",
        for_ai=False,
    )
    def remover_regra(self, ctx: Context, args: RuleIdArgs) -> Response[RoutineConfig]:
        with ctx.db.transaction():
            if not RoutineRepository(ctx.db).remove_rule(args.id):
                raise JarvisError(f"Regra #{args.id} não encontrada.")
            self._refresh_goals(ctx, [ctx.today])
        return self._config(ctx, "Regra apagada.")

    def _mode_name(self, ctx: Context, mode_id: int | None) -> str | None:
        if mode_id is None:
            return None
        modes = {m.id: m.name for m in RoutineRepository(ctx.db).modes()}
        if mode_id not in modes:
            raise JarvisError(f"Modo #{mode_id} não encontrado.")
        return modes[mode_id]

    @action(
        "ligar_agenda",
        "Escolhe o modo dos dias em que um compromisso está na agenda, ex.: Cálculo → Aula",
        args=LinkAgendaArgs,
        result=RoutineConfig,
        for_ai=False,
    )
    def ligar_agenda(self, ctx: Context, args: LinkAgendaArgs) -> Response[RoutineConfig]:
        with ctx.db.transaction():
            name = self._mode_name(ctx, args.mode_id)
            RoutineRepository(ctx.db).set_link(args.title, args.mode_id)
            self._refresh_goals(ctx, [ctx.today])
        if name is None:
            return self._config(ctx, f"“{args.title}” não muda mais o modo do dia.")
        return self._config(ctx, f"Dias com “{args.title}”: modo {name}.")

    @action(
        "modo_feriado",
        "Escolhe o modo dos feriados nacionais",
        args=HolidayModeArgs,
        result=RoutineConfig,
        for_ai=False,
    )
    def modo_feriado(self, ctx: Context, args: HolidayModeArgs) -> Response[RoutineConfig]:
        with ctx.db.transaction():
            name = self._mode_name(ctx, args.mode_id)
            RoutineRepository(ctx.db).set_holiday_mode(args.mode_id)
            self._refresh_goals(ctx, [ctx.today])
        text = f"Feriados: modo {name}." if name else "Feriados não mudam mais o modo do dia."
        return self._config(ctx, text)
