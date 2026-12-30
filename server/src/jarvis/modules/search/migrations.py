"""Migrations do módulo de busca. NUNCA editar uma versão publicada: criar a próxima."""

V1 = """
-- O sentido de cada texto, em números. O texto não se repete aqui: `hash` é a impressão digital
-- dele. Tudo isto se refaz a partir dos textos; apagar a tabela não perde nada.
CREATE TABLE search_vectors (
    hash   TEXT PRIMARY KEY,
    vector BLOB NOT NULL
) WITHOUT ROWID;
"""

ALL = [V1]  # versão N = ALL[N - 1]
