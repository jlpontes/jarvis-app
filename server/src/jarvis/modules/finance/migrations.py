"""Migrations do módulo de finanças. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT    NOT NULL CHECK (kind IN ('expense', 'income')),
    amount_cents INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer' AND amount_cents > 0),
    description  TEXT    NOT NULL CHECK (length(trim(description)) > 0),
    category     TEXT    NOT NULL CHECK (length(trim(category)) > 0),
    date         TEXT    NOT NULL CHECK (date(date) = date),
    created_at   TEXT    NOT NULL
);

CREATE INDEX transactions_date ON transactions (date);
"""

ALL = [V1]  # versão N = ALL[N - 1]
