"""Módulo "metas": aonde a pessoa quer chegar, medido pelo que ela já guarda no Jarvis.

Uma ideia só serve para tudo: juntar dinheiro, somar um hábito, acompanhar um número ou terminar
um projeto. Meta atrasada não vira cobrança: a tela mostra quanto falta e nada mais.
"""

from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from decimal import Decimal
from typing import Any

from jarvis.core.command import Command, Response
from jarvis.core.database import Database
from jarvis.core.dates import MONTHS
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, Undo, action
from jarvis.core.text import listed, plain
from jarvis.modules.evolution.models import ChartForm, ChartPoint, ChartTarget, ChartUnit, Series
from jarvis.modules.finance.money import to_cents
from jarvis.modules.goals import migrations, progress
from jarvis.modules.goals.models import (
    ChangeGoalArgs,
    EntryArgs,
    Follows,
    Goal,
    GoalEntry,
    GoalRefArgs,
    GoalStep,
    Measure,
    NewGoalArgs,
    NoArgs,
    Noted,
    NoteGoalArgs,
    SaveGoalArgs,
    StepAdded,
    StepArgs,
)
from jarvis.modules.goals.repository import EntryRow, GoalRepository, GoalRow
from jarvis.modules.investments.repository import InvestmentRepository
from jarvis.modules.routine.models import Habit, Unit
from jarvis.modules.routine.repository import RoutineRepository
from jarvis.modules.tasks.models import Task
from jarvis.modules.tasks.repository import TaskRepository

SHOWN_ENTRIES = 12
MAX_OPEN = 50

type Dispatch = Callable[[Command, Context], Response[Any]]


def _line(goal: Goal) -> str:
    """Uma meta em uma linha, para a IA. O que é conta sobre o futuro vai marcado."""
    text = goal.title
    if goal.measure is Measure.steps:
        done = sum(step.done for step in goal.steps)
        text += f": {done} de {len(goal.steps)} passos feitos" if goal.steps else ": sem passos"
    elif goal.current_text is None:
        text += f": alvo de {goal.target_text}, nada anotado"
    else:
        text += f": {goal.current_text}{' ESTIMADO' if goal.estimated else ''}"
        text += f", alvo de {goal.target_text}"
        if goal.reached:
            text += " (alcançado)"
        else:
            text += f"; faltam {goal.left_text}"
    if goal.done_on:
        return f"{text}. Concluída em {goal.done_on:%d/%m/%Y}"
    if goal.due:
        text += f"; prazo {goal.due:%d/%m/%Y}"
    if goal.needed_text:
        text += f"; para chegar no prazo, {goal.needed_text} por mês"
    if goal.forecast:
        text += (
            f"; ESTIMATIVA no ritmo dos últimos {goal.pace_days} dias: chega por volta de"
            f" {MONTHS[goal.forecast.month - 1]} de {goal.forecast.year}"
        )
    waiting = [step.title for step in goal.steps if not step.done]
    if waiting:
        text += f"; próximos passos: {', '.join(waiting[:5])}"
    return text


class GoalsModule(Module):
    name = "metas"

    def __init__(self, dispatch: Dispatch) -> None:
        self._dispatch = dispatch

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    # --- Achar e montar ---

    @staticmethod
    def _find(ctx: Context, wanted: str) -> GoalRow:
        """Pelo número ou pelo nome, sem acento; um pedaço serve se só uma tiver."""
        rows = GoalRepository(ctx.db).all()
        text = plain(wanted.strip().removeprefix("#"))
        found = [r for r in rows if text.isdigit() and r.id == int(text)]
        for group in ([r for r in rows if r.done_on is None], rows):  # as abertas valem mais
            found = found or [r for r in group if plain(r.title) == text]
            found = found or [r for r in group if text in plain(r.title) or plain(r.title) in text]
        if len(found) == 1:
            return found[0]
        names = listed([r.title for r in found or rows]) or "nenhuma"
        problem = "Mais de uma meta parecida" if found else f"Meta “{wanted}” não achada"
        raise JarvisError(f"{problem}. Metas: {names}.")

    def goals(self, ctx: Context) -> list[Goal]:
        repo = GoalRepository(ctx.db)
        entries, steps = repo.entries(), repo.steps()
        return [
            self._goal(ctx, row, entries[row.id], TaskRepository(ctx.db).several(steps[row.id]))
            for row in repo.all()
        ]

    def _one(self, ctx: Context, goal_id: int) -> Goal:
        return next(goal for goal in self.goals(ctx) if goal.id == goal_id)

    @staticmethod
    def _goal(
        ctx: Context, row: GoalRow, entries: Sequence[EntryRow], tasks: Sequence[Task]
    ) -> Goal:
        habit = progress.habit_of(ctx, row)
        now = progress.read(ctx, row, entries, tasks)
        target = len(tasks) or None if row.measure is Measure.steps else row.target
        down = target is not None and progress.shrinking(row, target, now.start)
        percent = remaining = None
        if now.current is not None and target:
            percent = progress.percent(now.current, target, now.start, down)
            remaining = progress.left(now.current, target, down)
        open_and_paced = row.done_on is None and row.measure is not Measure.steps
        ahead = (
            progress.forecast(now, remaining, down, ctx.today)
            if open_and_paced and remaining is not None
            else None
        )
        monthly = (
            progress.needed(remaining, row.due, ctx.today)
            if open_and_paced and remaining is not None
            else None
        )

        if monthly and habit and habit.unit is Unit.minutes:
            monthly = -(-monthly // 60) * 60  # horas cheias: "10 h 04 min por mês" é precisão falsa

        def show(value: int | None) -> str | None:
            return None if value is None else progress.show(row, value, habit)

        shown = entries[-SHOWN_ENTRIES:][::-1]
        return Goal(
            id=row.id,
            title=row.title,
            why=row.why,
            measure=row.measure,
            unit=row.unit,
            follows=row.follows,
            investment_id=row.investment_id,
            habit=habit.name if habit else None,
            habit_unit=habit.unit if habit else None,
            source=now.source,
            due=row.due,
            started=row.started,
            done_on=row.done_on,
            current=now.current,
            target=target,
            percent=percent,
            reached=remaining == 0,
            estimated=now.estimated,
            current_text=show(now.current),
            target_text=show(target),
            left_text=show(remaining),
            needed_text=show(monthly),
            pace_days=(ctx.today - now.since).days if ahead and now.since else None,
            forecast=ahead,
            steps=[
                GoalStep(task_id=t.id, title=t.title, due_date=t.due_date, done=t.done)
                for t in tasks
            ],
            entries=[
                GoalEntry(
                    id=e.id,
                    date=e.date,
                    text=progress.show(row, (e.total if e.total is not None else e.added) or 0),
                    added=e.added is not None,
                )
                for e in shown
            ],
        )

    # --- A IA ---

    def ai_context(self, ctx: Context) -> str | None:
        # Só os nomes: os números ela busca, para não responder com um valor de outra conversa.
        names = [row.title for row in GoalRepository(ctx.db).all() if row.done_on is None]
        return f"Metas: {'; '.join(names[:12])}" if names else None

    def undo_for(self, ctx: Context, action: str, args: Any) -> Undo | None:
        if action == "criar":
            return lambda made: Command(
                module=self.name, action="remover", args={"goal": str(made.id)}
            )
        if action == "anotar":
            return lambda made: Command(
                module=self.name, action="desanotar", args={"id": made.entry_id}
            )
        if action == "passo":
            return lambda made: Command(
                module="tarefas", action="remover", args={"id": made.task_id}
            )
        return None

    def state_of(self, ctx: Context, undo: Command) -> dict[str, Any] | None:
        repo = GoalRepository(ctx.db)
        if undo.action == "desanotar":
            entry = repo.entry(int(str(undo.args["id"])))
            return asdict(entry) if entry else None
        row = repo.find(int(str(undo.args["goal"])))
        if row is None:
            return None
        entries = [asdict(entry) for entry in repo.entries()[row.id]]
        # Só as tarefas que ainda existem: apagar um passo não muda a meta em si.
        steps = [task.id for task in TaskRepository(ctx.db).several(repo.steps()[row.id])]
        return {**asdict(row), "entries": entries, "steps": steps}

    def pin(self, ctx: Context, args: Any, sent: dict[str, Any]) -> dict[str, Any]:
        if isinstance(args, ChangeGoalArgs | GoalRefArgs | NoteGoalArgs | StepArgs):
            return {**sent, "goal": str(self._find(ctx, args.goal).id)}
        return sent

    def describe_target(self, ctx: Context, args: Any) -> str | None:
        if isinstance(args, ChangeGoalArgs | GoalRefArgs | NoteGoalArgs | StepArgs):
            goal = self._one(ctx, self._find(ctx, args.goal).id)
            now = f" ({goal.current_text})" if goal.current_text else ""
            return f"{goal.title}{now}"
        return None

    # --- Ações ---

    @action(
        "listar",
        "As metas e os projetos da pessoa: quanto já andou, quanto falta e a previsão",
        args=NoArgs,
        result=list[Goal],
        needs_ok=False,
        reads=True,
    )
    def listar(self, ctx: Context, args: NoArgs) -> Response[list[Goal]]:
        goals = self.goals(ctx)
        lines = [f"- {_line(goal)}." for goal in goals if goal.done_on is None]
        if done := [goal.title for goal in goals if goal.done_on]:
            lines.append(f"Concluídas: {listed(done[:10])}.")
        return Response.success("\n".join(lines) or "Nenhuma meta criada.", goals)

    @action(
        "historico",
        "Como o valor de uma meta mudou, do primeiro registro até hoje",
        args=GoalRefArgs,
        result=Series,
        needs_ok=False,
        reads=True,
        for_ai=False,
    )
    def historico(self, ctx: Context, args: GoalRefArgs) -> Response[Series]:
        repo = GoalRepository(ctx.db)
        row = self._find(ctx, args.goal)
        tasks = TaskRepository(ctx.db).several(repo.steps()[row.id])
        habit = progress.habit_of(ctx, row)
        unit = {
            Measure.money: ChartUnit.money,
            Measure.number: ChartUnit.hundredths,
        }.get(row.measure, ChartUnit.amount)
        if habit and habit.unit is Unit.minutes:
            unit = ChartUnit.minutes
        points = [
            ChartPoint(
                start=day,
                end=day,
                value=value,
                text="sem registro" if value is None else progress.show(row, value, habit),
                estimated=estimated,
                open=False,
            )
            for day, value, estimated in progress.history(ctx, row, repo.entries()[row.id], tasks)
        ]
        target = len(tasks) if row.measure is Measure.steps else row.target
        series = Series(
            key=f"goal-{row.id}",
            title=row.title,
            form=ChartForm.line,
            unit=unit,
            points=points,
            notes=[],
            target=ChartTarget(value=target, text=progress.show(row, target, habit))
            if target
            else None,
        )
        return Response.success(row.title, series)

    @action(
        "criar",
        "Cria uma meta ou um projeto: “quero juntar 5 mil para a viagem até junho”,"
        " “quero chegar a 78 kg”, “ler 12 livros este ano”, “projeto: reformar o quarto”",
        args=NewGoalArgs,
        result=Goal,
        needs_ok=False,
    )
    def criar(self, ctx: Context, args: NewGoalArgs) -> Response[Goal]:
        return self.salvar(ctx, SaveGoalArgs(**args.model_dump()))

    @action("salvar", "Cria ou edita uma meta", args=SaveGoalArgs, result=Goal, for_ai=False)
    def salvar(self, ctx: Context, args: SaveGoalArgs) -> Response[Goal]:
        repo = GoalRepository(ctx.db)
        with ctx.db.transaction():
            rows = repo.all()
            old = next((row for row in rows if row.id == args.id), None)
            if args.id and old is None:
                raise JarvisError(f"Meta #{args.id} não encontrada.")
            if old and args.current is not None:
                raise JarvisError("Para mudar o valor de hoje, anote um total novo na meta.")
            is_open = [row for row in rows if row.done_on is None and row.id != args.id]
            if any(plain(row.title) == plain(args.title) for row in is_open):
                raise JarvisError(f"Já existe uma meta chamada “{args.title}”.")
            if old is None and len(is_open) >= MAX_OPEN:
                raise JarvisError("Já há metas demais abertas. Conclua ou apague alguma antes.")
            if args.due and args.due < ctx.today and (old is None or old.due != args.due):
                raise JarvisError(f"O prazo {args.due:%d/%m/%Y} já passou.")
            row = self._row(ctx, args, old)
            if old and row.measure is not old.measure:
                raise JarvisError("O jeito de medir não muda depois. Crie outra meta.")
            goal_id = repo.save(row, ctx.now)
            if args.current is not None and self._takes_notes(row):
                repo.add_entry(goal_id, ctx.today, to_cents(args.current), None)
        goal = self._one(ctx, goal_id)
        what = "Meta corrigida" if old else "Meta criada"
        return Response.success(f"{what}: {_line(goal)}.", goal)

    @staticmethod
    def _takes_notes(row: GoalRow) -> bool:
        money = row.measure is Measure.money and row.follows is Follows.noted
        return money or row.measure is Measure.number

    def _row(self, ctx: Context, args: SaveGoalArgs, old: GoalRow | None) -> GoalRow:
        """Só guarda o que o jeito de medir usa: a IA às vezes preenche campos a mais."""
        measure = args.measure
        if measure is Measure.number and plain(args.unit or "") in ("reais", "real", "r$"):
            measure = Measure.money
        if measure is not Measure.steps and args.target is None:
            raise JarvisError("Falta o alvo da meta: quanto a pessoa quer alcançar?")
        habit = (
            self._habit(ctx, args.habit or args.title, old) if measure is Measure.habit else None
        )
        follows = args.follows if measure is Measure.money else Follows.noted
        chosen = args.investment_id if follows is Follows.invested else None
        if chosen and all(row.id != chosen for row in InvestmentRepository(ctx.db).all()):
            raise JarvisError("Esse investimento não existe mais.")
        return GoalRow(
            id=old.id if old else 0,
            title=args.title,
            why=args.why,
            measure=measure,
            target=self._target(args.target, measure, habit),
            unit=args.unit if measure is Measure.number else None,
            follows=follows,
            investment_id=chosen,
            habit_id=habit.id if habit else None,
            due=args.due,
            started=old.started if old else ctx.today,
            done_on=old.done_on if old else None,
        )

    @staticmethod
    def _habit(ctx: Context, wanted: str, old: GoalRow | None) -> Habit:
        repo = RoutineRepository(ctx.db)
        habits = repo.habits()
        if old and old.habit_id and (kept := repo.any_habit(old.habit_id)):
            habits.append(kept)  # um hábito arquivado continua servindo à meta que já o usava
        found = [h for h in habits if plain(h.name) == plain(wanted)]
        # "100 horas de estudo" já diz qual é, se só um hábito aparece no nome da meta.
        found = found or [h for h in habits if plain(h.name) in plain(wanted)]
        if len({h.id for h in found}) != 1:
            names = listed([h.name for h in repo.habits()]) or "nenhum"
            raise JarvisError(f"Qual hábito esta meta soma? Hábitos da rotina: {names}.")
        return found[0]

    @staticmethod
    def _target(value: Decimal | None, measure: Measure, habit: Habit | None) -> int | None:
        if value is None or measure is Measure.steps:
            return None
        if habit is None:
            return to_cents(value)
        if habit.unit is Unit.minutes:  # ninguém pensa numa meta de 6.000 minutos
            return round(value * 60)
        if value != value.to_integral_value():
            raise JarvisError(f"O alvo em {habit.name} é um número inteiro.")
        return int(value)

    @action(
        "anotar",
        "Anota quanto uma meta andou: “guardei 300 para a viagem”, “estou com 80 kg”,"
        " “terminei mais um livro”. Mande added OU total",
        args=NoteGoalArgs,
        result=Noted,
        needs_ok=False,
    )
    def anotar(self, ctx: Context, args: NoteGoalArgs) -> Response[Noted]:
        if (args.added is None) == (args.total is None):
            raise JarvisError("Diga quanto somou ou quanto está ao todo, um dos dois.")
        row = self._find(ctx, args.goal)
        if not self._takes_notes(row):
            goal = self._one(ctx, row.id)
            raise JarvisError(f"“{goal.title}” anda sozinha, com {goal.source}. Registre lá.")
        day = args.date or ctx.today
        if day > ctx.today:
            raise JarvisError("Essa data ainda não chegou.")
        entry_id = GoalRepository(ctx.db).add_entry(
            row.id,
            day,
            to_cents(args.total) if args.total is not None else None,
            to_cents(args.added) if args.added is not None else None,
        )
        goal = self._one(ctx, row.id)
        return Response.success(f"{_line(goal)}.", Noted(goal=goal, entry_id=entry_id))

    @action(
        "desanotar", "Apaga um valor anotado numa meta", args=EntryArgs, result=Goal, for_ai=False
    )
    def desanotar(self, ctx: Context, args: EntryArgs) -> Response[Goal]:
        repo = GoalRepository(ctx.db)
        entry = repo.entry(args.id)
        if entry is None:
            raise JarvisError("Essa anotação não existe mais.")
        repo.remove_entry(entry.id)
        goal = self._one(ctx, entry.goal_id)
        return Response.success(f"Anotação apagada em {goal.title}.", goal)

    @action(
        "passo",
        "Põe um passo (uma tarefa) numa meta ou num projeto que já existe",
        args=StepArgs,
        result=StepAdded,
        needs_ok=False,
    )
    def passo(self, ctx: Context, args: StepArgs) -> Response[StepAdded]:
        row = self._find(ctx, args.goal)
        if row.done_on:
            raise JarvisError(f"“{row.title}” já foi concluída. Reabra antes de pôr um passo.")
        sent: dict[str, Any] = {"title": args.title}
        if args.due_date:
            sent["due_date"] = args.due_date.isoformat()
        with ctx.db.transaction():
            made = self._dispatch(Command(module="tarefas", action="add", args=sent), ctx)
            if not made.ok or made.data is None:
                raise JarvisError(made.message)
            GoalRepository(ctx.db).add_step(row.id, made.data.id)
        goal = self._one(ctx, row.id)
        text = f"Passo novo em {goal.title}: {args.title}. Está também nas tarefas."
        return Response.success(text, StepAdded(goal=goal, task_id=made.data.id))

    @action(
        "mudar",
        "Muda o nome, o alvo ou o prazo de uma meta, ou a dá por concluída (done=true)",
        args=ChangeGoalArgs,
        result=Goal,
    )
    def mudar(self, ctx: Context, args: ChangeGoalArgs) -> Response[Goal]:
        changed = args.model_fields_set - {"goal"}
        if not changed:
            raise JarvisError("Nada para mudar. Mande o nome, o alvo, o prazo ou done.")
        repo = GoalRepository(ctx.db)
        with ctx.db.transaction():
            row = self._find(ctx, args.goal)
            if args.title is not None:
                if any(
                    plain(other.title) == plain(args.title)
                    for other in repo.all()
                    if other.id != row.id and other.done_on is None
                ):
                    raise JarvisError(f"Já existe uma meta chamada “{args.title}”.")
                row = replace(row, title=args.title)
            if args.target is not None:
                if row.measure is Measure.steps:
                    raise JarvisError(f"“{row.title}” é medida pelos passos: não tem um alvo.")
                habit = progress.habit_of(ctx, row)
                row = replace(row, target=self._target(args.target, row.measure, habit))
            if "due" in changed:
                if args.due and args.due < ctx.today:
                    raise JarvisError(f"O prazo {args.due:%d/%m/%Y} já passou.")
                row = replace(row, due=args.due)
            if args.done is not None:
                row = replace(row, done_on=(row.done_on or ctx.today) if args.done else None)
            repo.save(row, ctx.now)
        goal = self._one(ctx, row.id)
        what = "Meta concluída" if args.done else "Meta mudada"
        return Response.success(f"{what}: {_line(goal)}.", goal)

    @action(
        "remover",
        "Apaga uma meta. As tarefas dela continuam na lista",
        args=GoalRefArgs,
        result=Goal,
    )
    def remover(self, ctx: Context, args: GoalRefArgs) -> Response[Goal]:
        goal = self._one(ctx, self._find(ctx, args.goal).id)
        GoalRepository(ctx.db).remove(goal.id)
        kept = " As tarefas dela continuam na lista." if goal.steps else ""
        return Response.success(f"Meta apagada: {goal.title}.{kept}", goal)
