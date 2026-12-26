"""Migrations do módulo de extrato. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE account_imports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account     TEXT    NOT NULL CHECK (length(trim(account)) > 0),
    first_day   TEXT    NOT NULL CHECK (date(first_day) = first_day),
    last_day    TEXT    NOT NULL CHECK (date(last_day) = last_day),
    imported_at TEXT    NOT NULL
);

-- `amount_cents` tem sinal: positivo entrou, negativo saiu.
-- `line_key` diz que linha é, para o mesmo período trazido de novo não dobrar nada.
-- `owned` = 1: o lançamento nasceu do extrato e some com ele. 0: a pessoa já tinha lançado.
CREATE TABLE account_lines (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id      INTEGER NOT NULL REFERENCES account_imports (id) ON DELETE CASCADE,
    account        TEXT    NOT NULL,
    line_key       TEXT    NOT NULL,
    bank_id        TEXT,
    date           TEXT    NOT NULL CHECK (date(date) = date),
    title          TEXT    NOT NULL,
    description    TEXT    NOT NULL,
    place          TEXT    NOT NULL,
    amount_cents   INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer' AND amount_cents <> 0),
    kind           TEXT    NOT NULL,
    chosen         INTEGER NOT NULL DEFAULT 0 CHECK (chosen IN (0, 1)),
    transaction_id INTEGER UNIQUE REFERENCES transactions (id) ON DELETE SET NULL,
    owned          INTEGER NOT NULL DEFAULT 0 CHECK (owned IN (0, 1)),
    UNIQUE (account, line_key)
);
CREATE INDEX account_lines_import ON account_lines (import_id);
"""

ALL = [V1]  # versão N = ALL[N - 1]
