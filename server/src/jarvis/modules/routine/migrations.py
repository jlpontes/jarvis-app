"""Migrations do módulo de rotina. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- Um modo é um jeito de viver o dia (Normal, Aula, Viagem...). Tudo aqui é editável na tela.
CREATE TABLE routine_modes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1))
);

CREATE TABLE routine_habits (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    unit          TEXT    NOT NULL CHECK (unit IN ('check', 'minutes', 'pages')),
    note          TEXT,
    weekly_target INTEGER CHECK (weekly_target BETWEEN 1 AND 7),
    north         INTEGER NOT NULL DEFAULT 0 CHECK (north IN (0, 1)),
    archived      INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
);

-- O que um modo pede no dia: um hábito com meta, ou só um compromisso com título (ex.: Trabalho).
CREATE TABLE routine_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    mode_id    INTEGER NOT NULL REFERENCES routine_modes (id) ON DELETE CASCADE,
    habit_id   INTEGER REFERENCES routine_habits (id),
    title      TEXT,
    note       TEXT,
    start_time TEXT CHECK (start_time IS NULL OR strftime('%H:%M', start_time) = start_time),
    end_time   TEXT CHECK (end_time IS NULL OR strftime('%H:%M', end_time) = end_time),
    target     INTEGER CHECK (target > 0),
    min_target INTEGER CHECK (min_target > 0 AND min_target <= target),
    CHECK ((habit_id IS NULL) <> (title IS NULL)),
    CHECK ((habit_id IS NULL) = (target IS NULL)),
    UNIQUE (mode_id, habit_id)
);

-- Quando um modo vale sozinho: dias da semana ("0" = segunda), com período opcional (semestre).
CREATE TABLE routine_rules (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    mode_id    INTEGER NOT NULL REFERENCES routine_modes (id) ON DELETE CASCADE,
    label      TEXT,
    weekdays   TEXT    NOT NULL,
    start_date TEXT,
    end_date   TEXT,
    CHECK ((start_date IS NULL) = (end_date IS NULL)),
    CHECK (start_date <= end_date)
);

-- O modo escolhido à mão para um dia: vale mais que qualquer regra.
CREATE TABLE routine_days (
    date    TEXT    PRIMARY KEY,
    mode_id INTEGER NOT NULL REFERENCES routine_modes (id) ON DELETE CASCADE
);

-- A meta vai copiada: mudar a rotina depois não reescreve o passado.
CREATE TABLE routine_checkins (
    habit_id   INTEGER NOT NULL REFERENCES routine_habits (id),
    date       TEXT    NOT NULL,
    amount     INTEGER NOT NULL CHECK (amount > 0),
    target     INTEGER,
    min_target INTEGER,
    updated_at TEXT    NOT NULL,
    PRIMARY KEY (habit_id, date)
);
CREATE INDEX routine_checkins_date ON routine_checkins (date);

CREATE TABLE routine_settings (
    id    INTEGER PRIMARY KEY CHECK (id = 1),
    north TEXT
);

INSERT INTO routine_settings (id, north) VALUES (1, NULL);
INSERT INTO routine_modes (id, name, is_default) VALUES
    (1, 'Normal', 1), (2, 'Aula', 0), (3, 'Viagem', 0), (4, 'Caótico', 0), (5, 'Fim de semana', 0);
INSERT INTO routine_rules (mode_id, weekdays) VALUES (5, '5,6');
"""

V2 = """
-- Quando um compromisso com este nome está na agenda, o dia fica neste modo ("Cálculo" → Aula).
CREATE TABLE routine_links (
    title   TEXT    PRIMARY KEY,           -- sem acento e em minúsculas
    name    TEXT    NOT NULL,              -- como a pessoa escreveu
    mode_id INTEGER NOT NULL REFERENCES routine_modes (id) ON DELETE CASCADE
);
ALTER TABLE routine_settings ADD COLUMN holiday_mode_id INTEGER
    REFERENCES routine_modes (id) ON DELETE SET NULL;
"""

V3 = """
-- A hora de um aviso diário, se a pessoa quiser. `remind_since`: quando ela escolheu, para uma hora
-- que já tinha passado não virar um aviso atrasado.
ALTER TABLE routine_habits ADD COLUMN remind_at TEXT
    CHECK (remind_at IS NULL OR strftime('%H:%M', remind_at) = remind_at);
ALTER TABLE routine_habits ADD COLUMN remind_since TEXT;
"""

ALL = [V1, V2, V3]  # versão N = ALL[N - 1]
