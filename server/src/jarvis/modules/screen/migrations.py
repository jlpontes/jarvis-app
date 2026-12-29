"""Migrations do módulo de tela. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE screen_blocks (
    position INTEGER PRIMARY KEY,   -- a ordem na tela
    block    TEXT    NOT NULL UNIQUE
);
"""

ALL = [V1]  # versão N = ALL[N - 1]
