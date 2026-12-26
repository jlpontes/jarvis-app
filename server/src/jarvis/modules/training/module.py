"""Módulo "treino": lê o backup do GymApp e registra o hábito. Nunca escreve de volta."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from pydantic import ValidationError

from jarvis.core.command import Response
from jarvis.core.database import Database
from jarvis.core.errors import JarvisError
from jarvis.core.module import Context, Module, action
from jarvis.modules.routine.models import Habit, Unit
from jarvis.modules.routine.plan import Planner, monday_of
from jarvis.modules.routine.repository import Checkin, RoutineRepository
from jarvis.modules.training import migrations
from jarvis.modules.training.models import (
    NEWEST_FORMAT,
    GymBackup,
    GymSession,
    ImportArgs,
    LinkArgs,
    NoArgs,
    Training,
    TrainingSession,
    TrainingWeek,
)
from jarvis.modules.training.repository import TrainingRepository

WEEKS = 8
MAX_MINUTES = 240  # um treino esquecido aberto não vira 9 horas de academia

LOOK_BACK = 12  # treinos olhados para achar o ciclo das fichas
STOPPED = timedelta(days=21)


def _when(millis: float) -> datetime:
    return datetime.fromtimestamp(millis / 1000, UTC)


def _read(args: ImportArgs) -> GymBackup:
    try:
        backup = GymBackup.model_validate(args.backup)
    except ValidationError as exc:
        raise JarvisError(
            "Não parece um backup do GymApp. Lá, toque em Exportar backup (JSON)."
        ) from exc
    if backup.version > NEWEST_FORMAT:
        raise JarvisError("Este backup é de um GymApp mais novo que o Jarvis conhece.")
    return backup


def _to_session(raw: GymSession, ctx: Context) -> TrainingSession | None:
    """None para o que não é um treino terminado."""
    sets = sum(s.done for b in raw.blocks if not b.warmup for e in b.exercises for s in e.sets)
    if raw.finished is None or raw.finished <= raw.started or sets == 0:
        return None
    minutes = round((raw.finished - raw.started) / 60_000)
    return TrainingSession(
        id=raw.id,
        name=raw.name,
        date=_when(raw.started).astimezone(ctx.tz).date(),
        minutes=max(1, min(minutes, MAX_MINUTES)),
        sets=sets,
    )


def _kg(grams: int) -> str:
    return f"{grams / 1000:.1f} kg".replace(".", ",")


def next_name(names: Sequence[str]) -> str | None:
    """A próxima ficha, se as últimas deram duas voltas iguais (A, B, C, A, B, C). `names` vai do
    treino mais antigo ao mais novo."""
    for size in range(2, len(names) // 2 + 1):
        last = names[-size:]
        if last == names[-2 * size : -size] and len(set(last)) > 1:
            return last[0]
    return None


def next_workout(ctx: Context) -> tuple[int | None, str] | None:
    """(hábito ligado ao treino, próxima ficha). None se não há um ciclo recente."""
    repo = TrainingRepository(ctx.db)
    recent = repo.recent(LOOK_BACK)
    if not recent or ctx.today - recent[0].date > STOPPED:
        return None
    name = next_name([s.name for s in reversed(recent)])
    return (repo.habit_id(), name) if name else None


class TrainingModule(Module):
    name = "treino"

    def init(self, db: Database) -> None:
        for version, sql in enumerate(migrations.ALL, start=1):
            db.migrate(self.name, version, sql)

    def _habit(self, ctx: Context) -> Habit | None:
        wanted = TrainingRepository(ctx.db).habit_id()
        return next((h for h in RoutineRepository(ctx.db).habits() if h.id == wanted), None)

    def _state(self, ctx: Context) -> Training:
        repo = TrainingRepository(ctx.db)
        habit = self._habit(ctx)
        first = monday_of(ctx.today) - timedelta(weeks=WEEKS - 1)
        sessions = repo.between(first, ctx.today)
        starts = [first + timedelta(weeks=i) for i in range(WEEKS)]
        weight = repo.weight_until(ctx.today)
        before = repo.weight_until(weight[0] - timedelta(weeks=4)) if weight else None
        imported_at, exported_at = repo.imported()
        return Training(
            habit_id=habit.id if habit else None,
            imported_at=imported_at,
            exported_at=exported_at,
            total=repo.count(),
            recent=repo.recent(5),
            next_name=following[1] if (following := next_workout(ctx)) else None,
            weeks=[
                TrainingWeek(
                    start=start,
                    sessions=sum(monday_of(s.date) == start for s in sessions),
                    minutes=sum(s.minutes for s in sessions if monday_of(s.date) == start),
                )
                for start in starts
            ],
            weight_g=weight[1] if weight else None,
            weight_date=weight[0] if weight else None,
            weight_change_g=weight[1] - before[1] if weight and before else None,
        )

    @action(
        "resumo",
        "Treinos feitos no GymApp: últimos treinos, semanas recentes e peso do corpo",
        args=NoArgs,
        result=Training,
        needs_ok=False,
        reads=True,
    )
    def resumo(self, ctx: Context, args: NoArgs) -> Response[Training]:
        data = self._state(ctx)
        if not data.total:
            text = "Nenhum treino importado. Traga o backup do GymApp em Rotina → Treino."
            return Response.success(text, data)
        lines = [f"{data.total} treinos no total. Últimos:"]
        lines += [
            f"- {s.date:%d/%m} {s.name}: {s.minutes} min, {s.sets} séries" for s in data.recent
        ]
        if data.next_name:
            lines.append(f"Pelo ciclo das fichas, a próxima é {data.next_name}.")
        counts = ", ".join(f"{w.start:%d/%m}: {w.sessions}" for w in data.weeks[-4:])
        lines.append(f"Treinos por semana (começo da semana): {counts}.")
        if data.weight_g and data.weight_date:
            change = ""
            if data.weight_change_g is not None:
                sign = "+" if data.weight_change_g > 0 else ""
                change = f" ({sign}{_kg(data.weight_change_g)} em cerca de 4 semanas)"
            lines.append(f"Peso em {data.weight_date:%d/%m}: {_kg(data.weight_g)}{change}.")
        if data.exported_at:
            lines.append(f"Dados do backup de {data.exported_at.astimezone(ctx.tz):%d/%m}.")
        return Response.success("\n".join(lines), data)

    def _register(self, ctx: Context, habit: Habit, sessions: list[TrainingSession]) -> None:
        """O treino do dia entra no hábito. Nunca diminui o que já estava registrado."""
        repo = RoutineRepository(ctx.db)
        minutes: dict[date, int] = {}
        for session in sessions:
            minutes[session.date] = minutes.get(session.date, 0) + session.minutes
        for day, total in minutes.items():
            planner = Planner(repo, day, day)
            amount = 1 if habit.unit is Unit.check else min(total, 1440)
            if amount > planner.amount(day, habit.id):
                target, minimum = planner.goal(day, habit.id)
                repo.put_checkin(Checkin(habit.id, day, amount, target, minimum), ctx.now)

    @action(
        "importar",
        "Traz os treinos e o peso do backup JSON do GymApp",
        args=ImportArgs,
        result=Training,
        for_ai=False,
    )
    def importar(self, ctx: Context, args: ImportArgs) -> Response[Training]:
        backup = _read(args)
        repo = TrainingRepository(ctx.db)
        with ctx.db.transaction():
            known = repo.known()
            sessions: list[TrainingSession] = []
            for raw in backup.sessions:
                session = _to_session(raw, ctx)
                if session is not None and session.date <= ctx.today:
                    repo.put_session(session, _when(raw.started))
                    sessions.append(session)
            for entry in backup.body:
                if entry.weight:
                    day = _when(entry.date).astimezone(ctx.tz).date()
                    repo.put_weight(entry.id, day, round(entry.weight * 1000))
            repo.set_imported(ctx.now, backup.exported)
            if habit := self._habit(ctx):
                # Só os dias com novidade: o que a pessoa corrigiu nos outros fica como está.
                changed = {s.date for s in sessions if known.get(s.id) != s}
                today = [s for d in changed for s in repo.between(d, d)]
                self._register(ctx, habit, today)
        new = sum(s.id not in known for s in sessions)
        text = {0: "Tudo já estava aqui.", 1: "1 treino novo."}.get(new, f"{new} treinos novos.")
        return Response.success(text, self._state(ctx))

    @action(
        "ligar_habito",
        "Escolhe o hábito da rotina que os treinos importados registram",
        args=LinkArgs,
        result=Training,
        for_ai=False,
    )
    def ligar_habito(self, ctx: Context, args: LinkArgs) -> Response[Training]:
        repo = TrainingRepository(ctx.db)
        with ctx.db.transaction():
            habits = {h.id: h for h in RoutineRepository(ctx.db).habits()}
            habit = habits.get(args.habit_id) if args.habit_id is not None else None
            if args.habit_id is not None and habit is None:
                raise JarvisError(f"Hábito #{args.habit_id} não encontrado.")
            if habit is not None and habit.unit is Unit.pages:
                raise JarvisError("Escolha um hábito medido em minutos ou em feito/não feito.")
            repo.set_habit(args.habit_id)
            if habit is not None:
                self._register(ctx, habit, repo.between(date.min, ctx.today))
        text = (
            f"Os treinos registram {habit.name}." if habit else "Os treinos não registram hábito."
        )
        return Response.success(text, self._state(ctx))
