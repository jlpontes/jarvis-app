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

ALL = [V1]  # versão N = ALL[N - 1]
