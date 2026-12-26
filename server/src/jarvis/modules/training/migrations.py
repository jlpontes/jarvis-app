"""Migrations do módulo de treino. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- Cópia só de leitura do que está no backup do GymApp. O id é o dele: importar de novo não duplica.
CREATE TABLE training_sessions (
    id         TEXT    PRIMARY KEY,
    name       TEXT    NOT NULL,
    date       TEXT    NOT NULL,
    started_at TEXT    NOT NULL,
    minutes    INTEGER NOT NULL CHECK (minutes > 0),
    sets       INTEGER NOT NULL
);
CREATE INDEX training_sessions_date ON training_sessions (date);

CREATE TABLE training_body (
    id       TEXT    PRIMARY KEY,
    date     TEXT    NOT NULL,
    weight_g INTEGER NOT NULL CHECK (weight_g > 0)
);

CREATE TABLE training_settings (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    habit_id    INTEGER,
    imported_at TEXT,
    exported_at TEXT
);
INSERT INTO training_settings (id) VALUES (1);
"""

ALL = [V1]  # versão N = ALL[N - 1]
