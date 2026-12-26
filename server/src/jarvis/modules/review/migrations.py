"""Migrations do módulo de revisão. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE review_days (
    date       TEXT PRIMARY KEY,
    text       TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- `week` é a segunda-feira da semana revista. `focus` é o tema da semana seguinte.
CREATE TABLE review_weeks (
    week    TEXT PRIMARY KEY,
    learned TEXT,
    focus   TEXT,
    done_at TEXT NOT NULL
);
"""

ALL = [V1]  # versão N = ALL[N - 1]
