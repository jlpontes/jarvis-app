"""Migrations das sugestões. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- O que a pessoa respondeu. A sugestão em si é recalculada a cada vez.
CREATE TABLE suggestion_answers (
    key         TEXT PRIMARY KEY,
    answer      TEXT NOT NULL CHECK (answer IN ('accepted', 'dismissed', 'later')),
    until       TEXT,                      -- em 'later', o primeiro dia em que pode voltar
    undo        TEXT,                      -- em 'accepted', os comandos que desfazem (JSON)
    answered_at TEXT NOT NULL
);
"""

ALL = [V1]  # versão N = ALL[N - 1]
