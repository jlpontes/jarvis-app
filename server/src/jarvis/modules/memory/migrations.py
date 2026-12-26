"""Migrations do módulo de memória. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE memory_facts (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    text   TEXT    NOT NULL CHECK (length(trim(text)) > 0),
    search TEXT    NOT NULL,   -- sem acento
    date   TEXT    NOT NULL    -- quando foi guardado ou corrigido
);
"""

ALL = [V1]  # versão N = ALL[N - 1]
