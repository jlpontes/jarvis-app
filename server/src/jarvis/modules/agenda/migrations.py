"""Migrations do módulo de agenda. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
CREATE TABLE agenda_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    date       TEXT    NOT NULL CHECK (date(date) = date),
    start_time TEXT,
    end_time   TEXT,
    place      TEXT,
    weekly     INTEGER NOT NULL DEFAULT 0 CHECK (weekly IN (0, 1)),
    until      TEXT,               -- último dia da repetição; NULL = sem fim
    CHECK (end_time IS NULL OR (start_time IS NOT NULL AND end_time > start_time))
);

-- Cópia dos calendários assinados, refeita inteira a cada busca. Uma linha por dia do evento.
CREATE TABLE agenda_external (
    feed       TEXT NOT NULL,
    uid        TEXT NOT NULL,
    title      TEXT NOT NULL,
    date       TEXT NOT NULL,
    start_time TEXT,
    end_time   TEXT,
    place      TEXT
);
CREATE INDEX agenda_external_date ON agenda_external (date);

CREATE TABLE agenda_feeds (
    name       TEXT PRIMARY KEY,
    fetched_at TEXT,               -- a última busca que deu certo
    error      TEXT                -- por que a última falhou
);
"""

V2 = """
-- "Não tem nesta semana": o dia em que um compromisso semanal não acontece.
CREATE TABLE agenda_skips (
    event_id INTEGER NOT NULL REFERENCES agenda_events (id) ON DELETE CASCADE,
    date     TEXT    NOT NULL,
    PRIMARY KEY (event_id, date)
);
"""

V3 = """
-- As aulas a que a pessoa faltou. Diferente de agenda_skips, em que a aula não aconteceu.
CREATE TABLE agenda_absences (
    event_id INTEGER NOT NULL REFERENCES agenda_events (id) ON DELETE CASCADE,
    date     TEXT    NOT NULL,
    PRIMARY KEY (event_id, date)
);
"""

V4 = """
-- Aniversários e datas que voltam todo ano, no mesmo dia e mês.
ALTER TABLE agenda_events ADD COLUMN yearly INTEGER NOT NULL DEFAULT 0 CHECK (yearly IN (0, 1));
"""

ALL = [V1, V2, V3, V4]  # versão N = ALL[N - 1]
