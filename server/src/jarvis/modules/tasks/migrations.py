"""Migrations do módulo de tarefas. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    due_date   TEXT    CHECK (due_date IS NULL OR date(due_date) = due_date),
    priority   TEXT    NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
    done       INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
    created_at TEXT    NOT NULL,
    done_at    TEXT
);

CREATE INDEX tasks_done_due_date ON tasks (done, due_date);

-- Tarefas que vieram de outro lugar (ex.: o Jarvis em C++), para importar sem duplicar.
-- task_id vira NULL se a tarefa for apagada: assim, importar de novo não a ressuscita.
CREATE TABLE task_imports (
    source     TEXT    NOT NULL,
    source_id  INTEGER NOT NULL,
    task_id    INTEGER REFERENCES tasks (id) ON DELETE SET NULL,
    PRIMARY KEY (source, source_id)
);
"""

# Hora do aviso, "HH:MM" no fuso da pessoa. Só faz sentido junto de due_date (regra no módulo).
V2 = """
ALTER TABLE tasks ADD COLUMN due_time TEXT
    CHECK (due_time IS NULL OR strftime('%H:%M', due_time) = due_time);
"""

# Quando o prazo foi escolhido: marcar uma hora que já passou não é um aviso perdido.
V3 = "ALTER TABLE tasks ADD COLUMN due_set_at TEXT;"

# A repetição, em português ("toda segunda"), e a tarefa concluída que deu origem a esta.
V4 = """
ALTER TABLE tasks ADD COLUMN repeat TEXT;
ALTER TABLE tasks ADD COLUMN after_id INTEGER REFERENCES tasks (id) ON DELETE SET NULL;
"""

ALL = [V1, V2, V3, V4]  # versão N = ALL[N - 1]
