"""Migrations do módulo de faturas. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE card_statements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    card        TEXT    NOT NULL CHECK (length(trim(card)) > 0),
    due_date    TEXT    NOT NULL CHECK (date(due_date) = due_date),
    imported_at TEXT    NOT NULL,
    UNIQUE (card, due_date)
);

-- `amount_cents` tem sinal: positivo é cobrança, negativo é estorno ou pagamento.
-- `owned` = 1: o lançamento nasceu da fatura e some com ela. 0: a pessoa já tinha lançado.
CREATE TABLE card_items (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    statement_id   INTEGER NOT NULL REFERENCES card_statements (id) ON DELETE CASCADE,
    date           TEXT    NOT NULL CHECK (date(date) = date),
    title          TEXT    NOT NULL,
    merchant       TEXT    NOT NULL,
    name           TEXT    NOT NULL,
    amount_cents   INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer' AND amount_cents <> 0),
    kind           TEXT    NOT NULL,
    category       TEXT    NOT NULL,
    installment    INTEGER,
    installments   INTEGER,
    transaction_id INTEGER UNIQUE REFERENCES transactions (id) ON DELETE SET NULL,
    owned          INTEGER NOT NULL DEFAULT 0 CHECK (owned IN (0, 1))
);
CREATE INDEX card_items_statement ON card_items (statement_id);
CREATE INDEX card_items_merchant ON card_items (merchant);
"""

V2 = """
-- A pessoa escolheu esta categoria. "outros" escolhido vale para as próximas; o de palpite, não.
ALTER TABLE card_items ADD COLUMN chosen INTEGER NOT NULL DEFAULT 0 CHECK (chosen IN (0, 1));
"""

V3 = """
-- O total a pagar que a pessoa viu no banco. NULL: vale a soma do arquivo.
ALTER TABLE card_statements ADD COLUMN total_cents INTEGER
    CHECK (total_cents IS NULL OR (typeof(total_cents) = 'integer' AND total_cents > 0));
"""

V4 = """
-- 1: o total foi comparado com o do banco (pela pessoa, ou escrito na própria fatura).
ALTER TABLE card_statements ADD COLUMN checked INTEGER NOT NULL DEFAULT 0
    CHECK (checked IN (0, 1));
UPDATE card_statements SET checked = 1 WHERE total_cents IS NOT NULL;
"""

ALL = [V1, V2, V3, V4]  # versão N = ALL[N - 1]
