"""Migrations do módulo de foco. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE focus_sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL,
    habit_id   INTEGER,                    -- NULL = um assunto solto, nada a registrar
    minutes    INTEGER NOT NULL CHECK (minutes > 0),
    started_at TEXT    NOT NULL,
    ends_at    TEXT    NOT NULL,
    ended_at   TEXT,                       -- NULL = em andamento
    done       INTEGER,                    -- minutos que valeram
    alone      INTEGER NOT NULL DEFAULT 0  -- 1 = acabou sozinho, no tempo combinado
);
-- Um de cada vez, garantido pelo banco.
CREATE UNIQUE INDEX focus_running ON focus_sessions (ended_at IS NULL) WHERE ended_at IS NULL;
"""

ALL = [V1]  # versão N = ALL[N - 1]
