"""Migrations do módulo de metas. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE goals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    why           TEXT    NOT NULL DEFAULT '',
    measure       TEXT    NOT NULL CHECK (measure IN ('steps', 'money', 'habit', 'number')),
    -- Centavos em dinheiro, centésimos em número; minutos, páginas ou vezes em hábito.
    target        INTEGER CHECK (target > 0),
    unit          TEXT,                       -- "kg", "livros": só em número
    follows       TEXT    NOT NULL CHECK (follows IN ('noted', 'reserve', 'invested')),
    investment_id INTEGER,                    -- com 'invested': NULL = o total
    habit_id      INTEGER,
    due           TEXT,
    started       TEXT    NOT NULL,           -- o hábito conta a partir daqui
    done_on       TEXT,
    created_at    TEXT    NOT NULL,
    CHECK (measure = 'steps' OR target IS NOT NULL),
    CHECK (measure <> 'habit' OR habit_id IS NOT NULL)
);

-- O que a pessoa anotou: ou o total daquele dia, ou quanto somou.
CREATE TABLE goal_entries (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id INTEGER NOT NULL REFERENCES goals (id) ON DELETE CASCADE,
    date    TEXT    NOT NULL,
    total   INTEGER,
    added   INTEGER,
    CHECK ((total IS NULL) <> (added IS NULL))
);
CREATE INDEX goal_entries_goal ON goal_entries (goal_id, date);

-- Os passos são tarefas comuns: aparecem na lista e no plano do dia.
CREATE TABLE goal_steps (
    task_id INTEGER PRIMARY KEY,
    goal_id INTEGER NOT NULL REFERENCES goals (id) ON DELETE CASCADE
);
CREATE INDEX goal_steps_goal ON goal_steps (goal_id);
"""

ALL = [V1]  # versão N = ALL[N - 1]
