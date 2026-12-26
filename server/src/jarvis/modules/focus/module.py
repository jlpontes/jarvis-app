"""Módulo "foco": um tempo para uma coisa só. No fim, os minutos vão sozinhos para o hábito."""

from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

from pydantic import JsonValue

from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.focus import migrations
from jarvis.modules.focus.models import (
    LONGEST,
    SHORTEST,
    Focus,
    FocusState,
    NoArgs,
    StartArgs,
)
from jarvis.modules.focus.repository import FocusRepository
from jarvis.modules.routine.models import Habit, Unit
from jarvis.modules.routine.module import pick
from jarvis.modules.routine.plan import Planner
from jarvis.modules.routine.repository import RoutineRepository

type Dispatch = Callable[[Command, Context], Response[Any]]

USUAL = 50
JUST_NOW = timedelta(minutes=5)  # o toque em "Terminar" chegou depois do relógio
TELL_FOR = timedelta(hours=1)  # o Mac pode ter dormido: depois disso, o aviso já não serve


class FocusModule(Module):
    name = "foco"

    def __init__(self, dispatch: Dispatch) -> None:
        self._dispatch = dispatch

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def ai_context(self, ctx: Context) -> str | None:
        focus = self._current(ctx)
        if focus is None:
            return None
        start, end = focus.started_at.astimezone(ctx.tz), focus.ends_at.astimezone(ctx.tz)
        return f"Foco em andamento: {focus.title}, das {start:%H:%M} às {end:%H:%M}"

    # --- Terminar ---

    def close(self, ctx: Context, focus: Focus, done: int, alone: bool) -> tuple[Focus, str]:
        """Encerra e registra os minutos no hábito, no dia em que começou."""
        with ctx.db.transaction():
            end = focus.ends_at if alone else ctx.now
            text = f"{done} min de foco em {focus.title}."
            if not FocusRepository(ctx.db).end(focus.id, end, done, alone):
                return focus, text  # duas telas ao mesmo tempo: os minutos entram uma vez só
            if focus.habit_id is not None and done and self._timed(ctx, focus.habit_id):
                day = focus.started_at.astimezone(ctx.tz).date()
                args: dict[str, JsonValue] = {
                    "habit": f"#{focus.habit_id}",
                    "amount": done,
                    "date": day.isoformat(),
                }
                said = self._dispatch(Command(module="rotina", action="registrar", args=args), ctx)
                text = f"Anotei {done} min. {said.message}" if said.ok else text
        return focus.model_copy(update={"done": done}), text

    @staticmethod
    def _timed(ctx: Context, habit_id: int) -> bool:
        """O hábito pode ter sido arquivado, ou mudado de medida, no meio do foco."""
        habits = RoutineRepository(ctx.db).habits()
        return any(h.id == habit_id and h.unit is Unit.minutes for h in habits)

    def _current(self, ctx: Context) -> Focus | None:
        """O foco em andamento. Um que já passou da hora termina aqui, com o tempo combinado."""
        focus = FocusRepository(ctx.db).running()
        if focus is not None and focus.ends_at <= ctx.now:
            self.close(ctx, focus, focus.minutes, alone=True)
            return None
        return focus

    def notices(self, ctx: Context) -> Iterator[tuple[str, str, str]]:
        """Para o módulo de avisos: os que acabaram no tempo combinado."""
        self._current(ctx)
        for focus in FocusRepository(ctx.db).ended_alone(ctx.now - TELL_FOR):
            noted = focus.habit_id is not None and self._timed(ctx, focus.habit_id)
            where = "Já anotei na rotina. " if noted else ""
            text = f"{focus.minutes} min de {focus.title}. {where}Hora de uma pausa."
            yield f"focus:{focus.id}", "O foco acabou", text

    # --- Ações ---

    @action(
        "agora",
        "O foco em andamento, se houver",
        args=NoArgs,
        result=FocusState,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def agora(self, ctx: Context, args: NoArgs) -> Response[FocusState]:
        focus = self._current(ctx)
        text = f"{focus.title}, {focus.minutes} min" if focus else "Nenhum foco agora."
        return Response.success(text, FocusState(current=focus))

    @action(
        "comecar",
        "Começa AGORA um tempo de foco, com aviso no fim: “vou estudar por 50 minutos”, “começa um"
        " foco de 25”. No fim, os minutos entram sozinhos no hábito",
        args=StartArgs,
        result=FocusState,
        text_arg="title",
        needs_ok=False,
    )
    def comecar(self, ctx: Context, args: StartArgs) -> Response[FocusState]:
        if running := self._current(ctx):
            raise JarvisError(f"Já há um foco em andamento: {running.title}. Termine ele antes.")
        habit = self._habit(ctx, args)
        minutes = args.minutes or self._missing(ctx, habit)
        focus = FocusRepository(ctx.db).start(
            Focus(
                id=0,
                title=args.title or (habit.name if habit else "Foco"),
                habit_id=habit.id if habit else None,
                minutes=minutes,
                started_at=ctx.now,
                ends_at=ctx.now + timedelta(minutes=minutes),
                done=None,
            )
        )
        end = focus.ends_at.astimezone(ctx.tz)
        text = f"Foco em {focus.title}: {minutes} min, até as {end:%H:%M}. Eu aviso no fim."
        return Response.success(text, FocusState(current=focus))

    @staticmethod
    def _habit(ctx: Context, args: StartArgs) -> Habit | None:
        habits = RoutineRepository(ctx.db).habits()
        if args.habit:
            habit = pick(habits, args.habit, "o hábito")
            if habit.unit is not Unit.minutes:
                raise JarvisError(f"{habit.name} não é medido em minutos. Diga só o assunto.")
            return habit
        # Só o assunto, mas com o nome de um hábito: é ele.
        wanted = plain(args.title or "")
        timed = (h for h in habits if h.unit is Unit.minutes)
        return next((h for h in timed if plain(h.name) == wanted), None)

    @staticmethod
    def _missing(ctx: Context, habit: Habit | None) -> int:
        """O que falta para a meta de hoje; sem meta, ou já cumprida, um tempo comum."""
        if habit is None:
            return USUAL
        planner = Planner(RoutineRepository(ctx.db), ctx.today, ctx.today)
        target = planner.goal(ctx.today, habit.id)[0]
        left = (target or 0) - planner.amount(ctx.today, habit.id)
        return min(max(left, SHORTEST), LONGEST) if left > 0 else USUAL

    @action(
        "terminar",
        "Termina o foco em andamento e anota os minutos que passaram",
        args=NoArgs,
        result=Focus,
        needs_ok=False,
    )
    def terminar(self, ctx: Context, args: NoArgs) -> Response[Focus]:
        focus = self._current(ctx)
        if focus is None and (just := self._ended_now(ctx)):
            noted = " anotados" if just.habit_id is not None else ""
            return Response.success(f"Já tinha acabado: {just.done} min{noted}.", just)
        focus = focus or self._running(ctx)
        done = min(int((ctx.now - focus.started_at).total_seconds() // 60), focus.minutes)
        focus, text = self.close(ctx, focus, done, alone=False)
        return Response.success(text if done else "Menos de um minuto: não anotei nada.", focus)

    @action(
        "descartar",
        "Cancela o foco em andamento, sem anotar nada",
        args=NoArgs,
        result=Focus,
        needs_ok=False,
    )
    def descartar(self, ctx: Context, args: NoArgs) -> Response[Focus]:
        focus = FocusRepository(ctx.db).running()
        if focus is None:
            focus = self._ended_now(ctx)
            if focus and focus.done:
                raise JarvisError(
                    f"Esse foco já tinha acabado, com {focus.done} min anotados. Se não valeu,"
                    " corrija o hábito na Rotina."
                    if focus.habit_id is not None
                    else "Esse foco já tinha acabado."
                )
            raise JarvisError("Não há um foco em andamento.")
        FocusRepository(ctx.db).discard(focus.id)
        return Response.success(f"Foco em {focus.title} cancelado. Nada foi anotado.", focus)

    @staticmethod
    def _ended_now(ctx: Context) -> Focus | None:
        """O que acabou sozinho há instantes: o toque chegou logo depois do relógio."""
        ended = FocusRepository(ctx.db).ended_alone(ctx.now - JUST_NOW)
        return ended[-1] if ended else None

    def _running(self, ctx: Context) -> Focus:
        focus = self._current(ctx)
        if focus is None:
            raise JarvisError("Não há um foco em andamento.")
        return focus
