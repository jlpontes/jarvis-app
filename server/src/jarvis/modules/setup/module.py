"""Módulo "inicio": o que falta contar ao Jarvis, e um jeito rápido de montar a rotina.

Cada passo é conferido nos dados, e não marcado à mão: cadastrar por outra tela também conta.
"""

from collections.abc import Callable
from typing import Any

from jarvis.core.command import Command, Response
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.core.text import plain
from jarvis.modules.agenda.repository import AgendaRepository
from jarvis.modules.cards.repository import CardsRepository
from jarvis.modules.finance.models import Kind
from jarvis.modules.investments.repository import InvestmentRepository
from jarvis.modules.planning.repository import PlanningRepository
from jarvis.modules.routine.models import Mode, Unit
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.setup.models import (
    BuildRoutineArgs,
    HabitIn,
    HideArgs,
    NoArgs,
    Setup,
    SkipStepArgs,
    Step,
    StepKey,
    StepState,
    Where,
)
from jarvis.modules.suggestions.repository import SuggestionRepository

type Dispatch = Callable[[Command, Context], Response[Any]]

# Na ordem em que mais ajudam.
STEPS: list[tuple[StepKey, str, str]] = [
    (StepKey.routine, "Sua rotina", "Hoje passa a mostrar o que é agora, os hábitos e o plano."),
    (StepKey.income, "Quanto entra por mês", "Com isso ele prevê a sobra e diz se algo cabe."),
    (StepKey.bills, "Contas fixas", "Avisa antes de vencer, e você paga com um toque."),
    (StepKey.classes, "Aulas do semestre", "Muda a rotina nesses dias e conta as faltas."),
    (StepKey.reserve, "Quanto tem guardado", "Mostra por quantos meses isso paga a sua vida."),
    (StepKey.statement, "Fatura do cartão", "Separa os gastos e mostra as próximas parcelas."),
    (StepKey.investments, "Investimentos", "Estima o rendimento de cada dia pelo CDI."),
]
LONGEST_SHIFT = 14  # horas; mais que isso é hora trocada
_HIDDEN = "setup:hidden"


def _skip_key(key: StepKey) -> str:
    return f"setup:{key}"


def _is_done(ctx: Context, key: StepKey) -> bool:
    match key:
        case StepKey.routine:
            return any(mode.items for mode in RoutineRepository(ctx.db).modes())
        case StepKey.income | StepKey.bills:
            kind = Kind.income if key is StepKey.income else Kind.expense
            return any(bill.kind is kind for bill in PlanningRepository(ctx.db).bills())
        case StepKey.classes:
            repo = AgendaRepository(ctx.db)
            # Terapia toda semana não é aula: aula tem fim de semestre.
            return any(row.until for row in repo.weekly()) or bool(repo.feeds())
        case StepKey.reserve:
            return PlanningRepository(ctx.db).reserve() is not None
        case StepKey.statement:
            return bool(CardsRepository(ctx.db).statements())
        case StepKey.investments:
            return bool(InvestmentRepository(ctx.db).all())


def setup(ctx: Context) -> Setup:
    skipped = SuggestionRepository(ctx.db).silenced(ctx.today)
    steps = [
        Step(
            key=key,
            title=title,
            detail=detail,
            state=StepState.done
            if _is_done(ctx, key)
            else StepState.skipped
            if _skip_key(key) in skipped
            else StepState.todo,
        )
        for key, title, detail in STEPS
    ]
    left = sum(step.state is StepState.todo for step in steps)
    return Setup(steps=steps, left=left, hidden=_HIDDEN in skipped)


def _work(start: str, end: str | None) -> list[dict[str, Any]]:
    """O turno da noite vira dois pedaços, um de cada lado da meia-noite."""
    if end is None or end > start:
        return [{"title": "Trabalho", "start_time": start, "end_time": end}]
    hours = 24 + int(end[:2]) - int(start[:2])
    if hours > LONGEST_SHIFT:
        raise JarvisError(f"De {start} às {end} seriam {hours} horas de trabalho. Confira.")
    night = {"title": "Trabalho", "start_time": start, "end_time": "23:59"}
    return [night, {"title": "Trabalho", "start_time": "00:00", "end_time": end}]


def _line(habit: HabitIn, habit_id: int, small: bool) -> dict[str, Any]:
    """`small`: nos dias difíceis vale o mínimo."""
    if habit.unit is Unit.check:
        return {"habit_id": habit_id}
    target = (habit.min_target or habit.target) if small else habit.target
    return {"habit_id": habit_id, "target": target, "min_target": habit.min_target}


class SetupModule(Module):
    name = "inicio"

    def __init__(self, dispatch: Dispatch) -> None:
        self._dispatch = dispatch

    @action(
        "passos",
        "O que falta configurar no Jarvis: rotina, renda, contas, aulas, reserva, fatura e"
        " investimentos",
        args=NoArgs,
        result=Setup,
        needs_ok=False,
        reads=True,
    )
    def passos(self, ctx: Context, args: NoArgs) -> Response[Setup]:
        data = setup(ctx)
        waiting = [s for s in data.steps if s.state is StepState.todo]
        if not waiting:
            return Response.success("Tudo configurado.", data)
        listed = "\n".join(f"- {s.title}: {s.detail}" for s in waiting)
        return Response.success(f"Falta configurar, em Primeiros passos:\n{listed}", data)

    def _answer(self, ctx: Context, key: str, silence: bool) -> None:
        repo = SuggestionRepository(ctx.db)
        if silence:
            repo.answer(key, "dismissed", ctx.now)
        else:
            repo.forget(key)

    @action(
        "pular",
        "Diz que um passo não interessa, ou traz ele de volta",
        args=SkipStepArgs,
        result=Setup,
        for_ai=False,
    )
    def pular(self, ctx: Context, args: SkipStepArgs) -> Response[Setup]:
        self._answer(ctx, _skip_key(args.key), args.skip)
        return Response.success("Passo pulado." if args.skip else "Passo de volta.", setup(ctx))

    @action(
        "esconder",
        "Tira os primeiros passos de Hoje, ou traz de volta",
        args=HideArgs,
        result=Setup,
        for_ai=False,
    )
    def esconder(self, ctx: Context, args: HideArgs) -> Response[Setup]:
        self._answer(ctx, _HIDDEN, args.hide)
        text = "Fora de Meu dia. Continua em Mais → Primeiros passos." if args.hide else "Voltou."
        return Response.success(text, setup(ctx))

    @action(
        "montar_rotina",
        "Monta a primeira rotina: horários e hábitos, em todos os modos",
        args=BuildRoutineArgs,
        result=Setup,
        for_ai=False,
    )
    def montar_rotina(self, ctx: Context, args: BuildRoutineArgs) -> Response[Setup]:
        with ctx.db.transaction():
            modes = RoutineRepository(ctx.db).modes()
            if any(mode.items for mode in modes):
                raise JarvisError("Você já tem uma rotina. Mude o que quiser nos Ajustes.")
            if len({plain(h.name) for h in args.habits}) < len(args.habits):
                raise JarvisError("Há dois hábitos com o mesmo nome.")
            known = {plain(h.name): h.id for h in RoutineRepository(ctx.db).habits()}
            for habit in args.habits:
                fields = habit.model_dump(include={"name", "unit", "weekly_target", "north"})
                self._run(ctx, "salvar_habito", id=known.get(plain(habit.name)), **fields)
            ids = {plain(h.name): h.id for h in RoutineRepository(ctx.db).habits()}
            for mode in modes:
                items = self._items(mode, args, ids)
                self._run(ctx, "salvar_modo", id=mode.id, name=mode.name, items=items)
        return Response.success("Rotina montada. Ajuste o que quiser em Rotina.", setup(ctx))

    def _run(self, ctx: Context, do: str, **args: Any) -> None:
        response = self._dispatch(Command(module="rotina", action=do, args=args), ctx)
        if not response.ok:
            raise JarvisError(response.message)

    @staticmethod
    def _items(mode: Mode, args: BuildRoutineArgs, ids: dict[str, int]) -> list[dict[str, Any]]:
        name = plain(mode.name)
        weekend, trip = name == "fim de semana", name == "viagem"
        hard = trip or name == "caotico"
        items: list[dict[str, Any]] = []
        if args.wake and not (weekend or trip):
            items.append({"title": "Acordar", "start_time": args.wake})
        if args.work_start and not (weekend or trip):
            items += _work(args.work_start, args.work_end)
        for habit in args.habits:
            if habit.where is not Where.all and (habit.where is Where.weekend) != weekend:
                continue
            items.append(_line(habit, ids[plain(habit.name)], small=hard or name == "aula"))
        if args.sleep and not (weekend or trip):
            items.append({"title": "Dormir", "start_time": args.sleep})
        return items
