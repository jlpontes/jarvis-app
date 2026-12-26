"""Migrations do módulo de avisos. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- A chave (ex.: task:3:2026-12-26T15:00) é única: o mesmo aviso nunca sai duas vezes.
CREATE TABLE notices (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    key        TEXT    NOT NULL UNIQUE,
    title      TEXT    NOT NULL,
    text       TEXT    NOT NULL,
    created_at TEXT    NOT NULL,
    sent_at    TEXT,
    attempts   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE notice_settings (
    id           INTEGER PRIMARY KEY CHECK (id = 1),
    summary_time TEXT
        CHECK (summary_time IS NULL OR strftime('%H:%M', summary_time) = summary_time)
);

INSERT INTO notice_settings (id, summary_time) VALUES (1, '08:00');
"""

V2 = """
-- Os dois rituais nascem desligados: a pessoa escolhe a hora.
ALTER TABLE notice_settings ADD COLUMN evening_time TEXT
    CHECK (evening_time IS NULL OR strftime('%H:%M', evening_time) = evening_time);
ALTER TABLE notice_settings ADD COLUMN review_time TEXT
    CHECK (review_time IS NULL OR strftime('%H:%M', review_time) = review_time);
"""

ALL = [V1, V2]  # versão N = ALL[N - 1]
