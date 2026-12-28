"""Migrations do salário. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- O combinado com a empresa. Mudar cria outra linha: os meses anteriores não mudam.
CREATE TABLE payroll_terms (
    from_month    TEXT    PRIMARY KEY,
    gross_cents   INTEGER NOT NULL CHECK (typeof(gross_cents) = 'integer' AND gross_cents > 0),
    weekly_hours  INTEGER NOT NULL CHECK (weekly_hours BETWEEN 1 AND 44),
    taxed         INTEGER NOT NULL CHECK (taxed IN (0, 1)),       -- INSS e imposto de renda
    dependents    INTEGER NOT NULL CHECK (dependents >= 0),
    pension_rate  INTEGER CHECK (pension_rate > 0),               -- centésimos de % do bruto
    pension_cents INTEGER CHECK (pension_cents > 0),              -- ou um valor fixo
    other_cents   INTEGER NOT NULL CHECK (other_cents >= 0),
    pays_extra    INTEGER NOT NULL CHECK (pays_extra IN (0, 1)),  -- 0 = banco de horas
    extra_rate    INTEGER NOT NULL CHECK (extra_rate BETWEEN 0 AND 300),
    CHECK (pension_rate IS NULL OR pension_cents IS NULL)
);

-- O que a pessoa informou de cada mês. NULL = não informou.
CREATE TABLE payroll_months (
    month            TEXT    PRIMARY KEY,
    expected_minutes INTEGER CHECK (expected_minutes >= 0),
    worked_minutes   INTEGER CHECK (worked_minutes >= 0),
    special_minutes  INTEGER NOT NULL DEFAULT 0 CHECK (special_minutes >= 0),
    actual_cents     INTEGER CHECK (actual_cents >= 0)
);
"""

V2 = """
-- Qual receita fixa das Finanças é este salário, seja qual for o nome dela.
CREATE TABLE payroll_income (
    id      INTEGER PRIMARY KEY CHECK (id = 1),
    bill_id INTEGER NOT NULL
);
"""

ALL = [V1, V2]  # versão N = ALL[N - 1]
