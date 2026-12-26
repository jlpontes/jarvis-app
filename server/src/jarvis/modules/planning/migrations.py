"""Migrations do módulo de planejamento. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE planning_budgets (
    category    TEXT    PRIMARY KEY CHECK (length(trim(category)) > 0),
    limit_cents INTEGER NOT NULL CHECK (typeof(limit_cents) = 'integer' AND limit_cents > 0)
);

-- Contas e receitas que se repetem todo mês. `first_month` é o primeiro mês em que valem.
CREATE TABLE planning_bills (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    kind         TEXT    NOT NULL CHECK (kind IN ('expense', 'income')),
    amount_cents INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer' AND amount_cents > 0),
    category     TEXT    NOT NULL,
    day          INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    first_month  TEXT    NOT NULL,
    archived     INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
);

-- Apagar o lançamento reabre a conta sozinho.
CREATE TABLE planning_payments (
    bill_id        INTEGER NOT NULL REFERENCES planning_bills (id),
    month          TEXT    NOT NULL,
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions (id) ON DELETE CASCADE,
    PRIMARY KEY (bill_id, month)
);

-- Quanto a pessoa disse ter guardado, com a data. O Jarvis nunca calcula este número sozinho.
CREATE TABLE planning_reserves (
    date         TEXT    PRIMARY KEY,
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0)
);

CREATE TABLE planning_settings (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    goal_months INTEGER CHECK (goal_months > 0),
    cost_cents  INTEGER CHECK (cost_cents > 0)
);
INSERT INTO planning_settings (id) VALUES (1);
"""

V2 = """
-- Cobrada sozinha no cartão: não pede "Paguei", chega com a fatura.
ALTER TABLE planning_bills ADD COLUMN on_card INTEGER NOT NULL DEFAULT 0 CHECK (on_card IN (0, 1));
-- 0 = o lançamento já existia e só foi ligado à conta: desfazer não o apaga.
ALTER TABLE planning_payments ADD COLUMN owned INTEGER NOT NULL DEFAULT 1 CHECK (owned IN (0, 1));

-- "SMARTFIT" na fatura é a conta "Academia": a pessoa confirmou uma vez.
CREATE TABLE planning_aliases (
    place   TEXT    PRIMARY KEY,
    bill_id INTEGER NOT NULL REFERENCES planning_bills (id) ON DELETE CASCADE
);
-- Parece, mas a pessoa disse que este lançamento não paga esta conta.
CREATE TABLE planning_refusals (
    bill_id        INTEGER NOT NULL REFERENCES planning_bills (id) ON DELETE CASCADE,
    transaction_id INTEGER NOT NULL REFERENCES transactions (id) ON DELETE CASCADE,
    PRIMARY KEY (bill_id, transaction_id)
);
"""

ALL = [V1, V2]  # versão N = ALL[N - 1]
