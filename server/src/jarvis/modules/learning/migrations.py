"""Migrations do módulo de aprendizado. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE learning_notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT    NOT NULL CHECK (kind IN ('insight', 'guide')),
    title       TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    body        TEXT    NOT NULL,
    tags        TEXT    NOT NULL,           -- "jcl,sql"
    search      TEXT    NOT NULL,           -- tudo junto, sem acento
    date        TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL,
    next_recall TEXT,                       -- NULL = não volta mais
    step        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX learning_notes_recall ON learning_notes (next_recall);

CREATE TABLE learning_settings (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    last_recall TEXT  -- o último dia em que uma nota foi relembrada
);
INSERT INTO learning_settings (id) VALUES (1);
"""

ALL = [V1]  # versão N = ALL[N - 1]
