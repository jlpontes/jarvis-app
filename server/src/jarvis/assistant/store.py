"""Conversa e propostas no SQLite. Todo o SQL do assistente mora aqui."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from jarvis.assistant.llm import Message
from jarvis.assistant.models import ActionDone, Proposal, ProposalStatus, Turn, UndoState
from jarvis.core.command import Command
from jarvis.core.database import Database

# NUNCA editar uma versão publicada: criar a próxima.
V1 = """
CREATE TABLE assistant_turns (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_text  TEXT NOT NULL,
    reply      TEXT NOT NULL DEFAULT '',
    actions    TEXT NOT NULL DEFAULT '[]',
    trace      TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE assistant_proposals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id    INTEGER NOT NULL REFERENCES assistant_turns (id) ON DELETE CASCADE,
    module     TEXT NOT NULL,
    action     TEXT NOT NULL,
    args       TEXT NOT NULL,
    title      TEXT NOT NULL,
    target     TEXT,
    changes    TEXT NOT NULL DEFAULT '[]',
    status     TEXT NOT NULL DEFAULT 'pending',
    result     TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE INDEX assistant_proposals_turn ON assistant_proposals (turn_id);
"""

# Como desfazer cada ação que a IA fez sozinha. `position` = o lugar dela em `actions`.
V2 = """
CREATE TABLE assistant_undos (
    turn_id    INTEGER NOT NULL REFERENCES assistant_turns (id) ON DELETE CASCADE,
    position   INTEGER NOT NULL CHECK (position >= 0),
    module     TEXT NOT NULL,
    action     TEXT NOT NULL,
    args       TEXT NOT NULL,
    state      TEXT NOT NULL,  -- como ficou logo depois da ação (JSON)
    created_at TEXT NOT NULL,
    done_at    TEXT,
    PRIMARY KEY (turn_id, position)
);
"""

# O que a pessoa aprovou e se desfaz entra em `actions`, na posição guardada aqui.
V3 = "ALTER TABLE assistant_proposals ADD COLUMN position INTEGER CHECK (position >= 0);"

ALL = [V1, V2, V3]
PROPOSAL_LIFETIME = timedelta(hours=24)
INTERRUPTED = "Parei no meio desta resposta. O que já tinha feito está abaixo."
UNSURE = "O Jarvis parou no meio desta ação. Confira se ela aconteceu antes de pedir de novo."


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _proposal(row: sqlite3.Row) -> Proposal:
    return Proposal(
        id=row["id"],
        module=row["module"],
        action=row["action"],
        title=row["title"],
        target=row["target"],
        changes=json.loads(row["changes"]),
        status=ProposalStatus(row["status"]),
        result=row["result"],
        position=row["position"],
    )


class ConversationStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def init(db: Database) -> None:
        for version, sql in enumerate(ALL, start=1):
            db.migrate("assistente", version, sql)

    # --- Turnos ---

    def start_turn(self, user_text: str, now: datetime) -> int:
        with self._db.transaction():
            cursor = self._db.execute(
                "INSERT INTO assistant_turns (user_text, created_at) VALUES (?, ?)",
                (user_text, _stamp(now)),
            )
        return int(cursor.lastrowid or 0)

    def save_progress(self, turn_id: int, actions: list[ActionDone], trace: list[Message]) -> None:
        """A cada ação feita: se o Jarvis parar agora, a conversa ainda sabe o que ele fez."""
        self.finish_turn(turn_id, "", actions, trace)

    def finish_turn(
        self, turn_id: int, reply: str, actions: list[ActionDone], trace: list[Message]
    ) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_turns SET reply = ?, actions = ?, trace = ? WHERE id = ?",
                (
                    reply,
                    json.dumps([a.model_dump() for a in actions], ensure_ascii=False),
                    json.dumps(trace, ensure_ascii=False),
                    turn_id,
                ),
            )

    def add_action(self, turn_id: int, proposal_id: int, action: ActionDone) -> int:
        """O que veio de um cartão aprovado, no fim da lista. Devolve a posição."""
        with self._db.transaction():
            row = self._db.query_one("SELECT actions FROM assistant_turns WHERE id = ?", (turn_id,))
            actions: list[Any] = json.loads(row["actions"]) if row is not None else []
            position = len(actions)
            actions.append(action.model_dump())
            self._db.execute(
                "UPDATE assistant_turns SET actions = ? WHERE id = ?",
                (json.dumps(actions, ensure_ascii=False), turn_id),
            )
            self._db.execute(
                "UPDATE assistant_proposals SET position = ? WHERE id = ?", (position, proposal_id)
            )
        return position

    def recover(self) -> None:
        """Na subida: o que ficou pela metade porque o Jarvis parou no meio de uma resposta."""
        with self._db.transaction():
            self._db.execute(
                "DELETE FROM assistant_turns WHERE reply = '' AND actions = '[]' AND NOT EXISTS"
                " (SELECT 1 FROM assistant_proposals p WHERE p.turn_id = assistant_turns.id)"
            )
            self._db.execute(
                "UPDATE assistant_turns SET reply = ? WHERE reply = ''", (INTERRUPTED,)
            )
            # Aprovado, mas sem resultado: não dá para saber se a ação terminou.
            self._db.execute(
                "UPDATE assistant_proposals SET status = 'failed', result = ?"
                " WHERE status = 'done' AND result IS NULL",
                (UNSURE,),
            )

    def drop_turn(self, turn_id: int) -> None:
        with self._db.transaction():
            self._db.execute("DELETE FROM assistant_turns WHERE id = ?", (turn_id,))

    def clear(self) -> None:
        with self._db.transaction():
            self._db.execute("DELETE FROM assistant_turns")

    def _turn(self, row: sqlite3.Row) -> Turn:
        proposals = self._db.query(
            "SELECT * FROM assistant_proposals WHERE turn_id = ? ORDER BY id", (row["id"],)
        )
        actions = [ActionDone.model_validate(a) for a in json.loads(row["actions"])]
        for undo in self._db.query(
            "SELECT position, done_at FROM assistant_undos WHERE turn_id = ?", (row["id"],)
        ):
            if undo["position"] < len(actions):
                state = UndoState.done if undo["done_at"] else UndoState.ready
                actions[undo["position"]].undo = state
        return Turn(
            id=row["id"],
            user_text=row["user_text"],
            reply=row["reply"],
            actions=actions,
            proposals=[_proposal(p) for p in proposals],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def turn(self, turn_id: int) -> Turn | None:
        row = self._db.query_one("SELECT * FROM assistant_turns WHERE id = ?", (turn_id,))
        return self._turn(row) if row is not None else None

    def recent(self, limit: int) -> list[Turn]:
        """Os últimos turnos terminados, do mais antigo para o mais novo."""
        rows = self._db.query(
            "SELECT * FROM assistant_turns WHERE reply <> '' ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [self._turn(row) for row in reversed(rows)]

    def trace(self, turn_id: int) -> list[Message]:
        row = self._db.query_one("SELECT trace FROM assistant_turns WHERE id = ?", (turn_id,))
        return json.loads(row["trace"]) if row is not None else []

    # --- Desfazer ---

    def keep_undo(
        self, turn_id: int, position: int, cmd: Command, state: str, now: datetime
    ) -> None:
        """Se a conversa foi apagada no meio, não há onde guardar, e o que foi feito fica."""
        with self._db.transaction():
            self._db.execute(
                "INSERT INTO assistant_undos"
                " (turn_id, position, module, action, args, state, created_at)"
                " SELECT id, ?, ?, ?, ?, ?, ? FROM assistant_turns WHERE id = ?",
                (
                    position,
                    cmd.module,
                    cmd.action,
                    json.dumps(cmd.args, ensure_ascii=False),
                    state,
                    _stamp(now),
                    turn_id,
                ),
            )

    def claim_undo(self, turn_id: int, position: int, now: datetime) -> tuple[Command, str] | None:
        """O comando que desfaz e como estava, uma vez só: o segundo toque não acha nada."""
        with self._db.transaction():
            row = self._db.query_one(
                "UPDATE assistant_undos SET done_at = ?"
                " WHERE turn_id = ? AND position = ? AND done_at IS NULL"
                " RETURNING module, action, args, state",
                (_stamp(now), turn_id, position),
            )
        if row is None:
            return None
        cmd = Command(module=row["module"], action=row["action"], args=json.loads(row["args"]))
        return cmd, row["state"]

    def drop_undo(self, turn_id: int, position: int) -> None:
        """Não dá mais para desfazer: o botão some."""
        with self._db.transaction():
            self._db.execute(
                "DELETE FROM assistant_undos WHERE turn_id = ? AND position = ?",
                (turn_id, position),
            )

    def release_undo(self, turn_id: int, position: int) -> None:
        """Não deu para desfazer: continua como estava."""
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_undos SET done_at = NULL WHERE turn_id = ? AND position = ?",
                (turn_id, position),
            )

    # --- Propostas ---

    def propose(
        self,
        turn_id: int,
        cmd: Command,
        title: str,
        target: str | None,
        changes: list[str],
        now: datetime,
    ) -> int:
        with self._db.transaction():
            self._replace_same(turn_id, cmd, target)
            cursor = self._db.execute(
                "INSERT INTO assistant_proposals"
                " (turn_id, module, action, args, title, target, changes, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    turn_id,
                    cmd.module,
                    cmd.action,
                    json.dumps(cmd.args, ensure_ascii=False),
                    title,
                    target,
                    json.dumps(changes, ensure_ascii=False),
                    _stamp(now),
                ),
            )
        return int(cursor.lastrowid or 0)

    def _replace_same(self, turn_id: int, cmd: Command, target: str | None) -> None:
        """Dois cartões para a mesma coisa, aprovados os dois, fariam tudo em dobro. É a mesma se
        os dados são iguais, ou se muda os mesmos campos do mesmo item. Um hábito novo só nasce uma
        vez, até na mesma resposta. De um plano do dia, vale o mais novo."""
        birth = cmd.action in ("novo_habito", "marcar")
        for row in self._db.query(
            "SELECT id, args, target FROM assistant_proposals"
            " WHERE status = 'pending' AND turn_id <= ? AND module = ? AND action = ?",
            (turn_id if birth else turn_id - 1, cmd.module, cmd.action),
        ):
            args = json.loads(row["args"])
            fields = (
                target is not None and target == row["target"] and args.keys() == cmd.args.keys()
            )
            if fields or args == cmd.args or (birth and target == row["target"]):
                self._db.execute(
                    "UPDATE assistant_proposals SET status = 'replaced' WHERE id = ?", (row["id"],)
                )

    def expire(self, now: datetime) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_proposals SET status = 'expired'"
                " WHERE status = 'pending' AND created_at < ?",
                (_stamp(now - PROPOSAL_LIFETIME),),
            )
            self._db.execute(
                "DELETE FROM assistant_undos WHERE done_at IS NULL AND created_at < ?",
                (_stamp(now - PROPOSAL_LIFETIME),),
            )

    def asked_at(self, proposal_id: int) -> datetime:
        row = self._db.query_one(
            "SELECT created_at FROM assistant_proposals WHERE id = ?", (proposal_id,)
        )
        assert row is not None
        return datetime.fromisoformat(row["created_at"])

    def claim(self, proposal_id: int, status: ProposalStatus, now: datetime) -> bool:
        """Tira a proposta da fila. Só um pedido consegue: dois toques não executam duas vezes."""
        with self._db.transaction():
            cursor = self._db.execute(
                "UPDATE assistant_proposals SET status = ?, decided_at = ?"
                " WHERE id = ? AND status = 'pending'",
                (status, _stamp(now), proposal_id),
            )
        return cursor.rowcount == 1

    def set_result(self, proposal_id: int, status: ProposalStatus, result: str) -> None:
        with self._db.transaction():
            self._db.execute(
                "UPDATE assistant_proposals SET status = ?, result = ? WHERE id = ?",
                (status, result, proposal_id),
            )

    def proposal(self, proposal_id: int) -> tuple[Proposal, int, Command] | None:
        """A proposta, o turno dela e o comando que ela executa."""
        row: Any = self._db.query_one(
            "SELECT * FROM assistant_proposals WHERE id = ?", (proposal_id,)
        )
        if row is None:
            return None
        cmd = Command(module=row["module"], action=row["action"], args=json.loads(row["args"]))
        return _proposal(row), int(row["turn_id"]), cmd
