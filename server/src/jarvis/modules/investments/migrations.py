"""Migrations dos investimentos. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- `rate`: centésimos de por cento. Em 'fixed' é a taxa por ano (1250 = 12,5% a.a.); nos outros,
-- a parte do CDI (11000 = 110% do CDI). NULL = sem taxa combinada.
CREATE TABLE investments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    kind       TEXT    NOT NULL CHECK (kind IN ('cdi', 'fixed', 'pension', 'other')),
    rate       INTEGER CHECK (rate > 0),
    taxed      INTEGER NOT NULL DEFAULT 1 CHECK (taxed IN (0, 1)),
    note       TEXT    NOT NULL DEFAULT '',
    created_at TEXT    NOT NULL
);

-- 'own' = aporte da pessoa, 'company' = da empresa, 'withdraw' = retirada,
-- 'balance' = o saldo de verdade nesse dia, com o rendimento que ele revelou.
CREATE TABLE investment_moves (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    investment_id INTEGER NOT NULL REFERENCES investments (id) ON DELETE CASCADE,
    date          TEXT    NOT NULL CHECK (date(date) = date),
    kind          TEXT    NOT NULL CHECK (kind IN ('own', 'company', 'withdraw', 'balance')),
    amount_cents  INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer' AND amount_cents >= 0)
);
CREATE INDEX investment_moves_date ON investment_moves (investment_id, date, id);

-- O aporte automático de todo mês. Mudar o valor cria outra linha: o passado não muda.
CREATE TABLE investment_plans (
    investment_id INTEGER NOT NULL REFERENCES investments (id) ON DELETE CASCADE,
    from_date     TEXT    NOT NULL,
    own_cents     INTEGER NOT NULL CHECK (own_cents >= 0),
    company_cents INTEGER NOT NULL CHECK (company_cents >= 0),
    day           INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    PRIMARY KEY (investment_id, from_date)
);

-- CDI por ano, em centésimos de por cento, do Banco Central ou informado pela pessoa.
CREATE TABLE cdi_rates (
    date TEXT    PRIMARY KEY,
    rate INTEGER NOT NULL CHECK (rate > 0)
);
"""

V2 = """
-- IPCA acumulado em 12 meses, em centésimos de por cento, do Banco Central. Pode ser negativo.
CREATE TABLE inflation_rates (
    month TEXT    PRIMARY KEY,
    rate  INTEGER NOT NULL CHECK (typeof(rate) = 'integer')
);
"""

ALL = [V1, V2]  # versão N = ALL[N - 1]
