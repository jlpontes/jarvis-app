# Restaurar um backup

Os backups são arquivos SQLite completos e autossuficientes em `~/Jarvis-backups`
(`jarvis-AAAA-MM-DD-HHMMSS.db`, horário de São Paulo). Dá para abrir qualquer um com
`sqlite3 arquivo.db` para conferir antes.

## No Mac (instalação nativa)

```bash
make restaurar      # mostra a lista, pergunta e religa o Jarvis
make restaurar ARQUIVO=~/Downloads/jarvis-....jarvis   # uma cópia cifrada: pede a senha
```

## Passo a passo (Docker)

```bash
ls ~/Jarvis-backups                                # escolha o backup
make restore FILE=jarvis-2026-11-17-030000.db      # só o nome do arquivo
```

O `make restore`:

1. para os containers `jarvis` e `backup`, para ninguém escrever no banco durante a troca;
2. confere o arquivo (`PRAGMA integrity_check` e se ele tem a tabela `schema_migrations` do Jarvis)
   e recusa se algo estiver errado, sem mexer no banco atual;
3. guarda o banco atual como `pre-restore-<data>.db` na mesma pasta, o seu "desfazer";
4. copia o backup para o banco pela API de backup do SQLite;
5. sobe os containers de novo.

Depois, abra o app e confira. Para **desfazer** o restore:
`make restore FILE=pre-restore-<data>.db`.

## Sem Docker (desenvolvimento)

```bash
cd server
uv run jarvis restore ~/.jarvis-app-dev/backups/jarvis-AAAA-MM-DD-HHMMSS.db   # com o make dev parado
```

## Registro de restores testados

| Data | Onde | O que foi feito | Resultado |
|---|---|---|---|
| 2026-11-17 | Mac, instalação igual à da imagem (venv não editável, `JARVIS_ENV=production`, pastas temporárias), **sem Docker** | 2 tarefas → `backup.sh` → removi "Pagar luz" → parei a API → `jarvis restore` → subi a API | ✅ "Pagar luz" voltou; `pre-restore-*.db` criado; nenhum `-wal`/`-shm` sobrando |
| 2026-12-25 | Mac, versão instalada com `make install`, em pastas temporárias | criei uma tarefa → backup → criei outra → restore; depois restaurei o backup diário real nas mesmas pastas | ✅ a segunda tarefa sumiu, `pre-restore-*.db` criado, banco real intacto |
| 2026-12-26 | Mac, pastas temporárias, com cópias dos backups reais | restaurei o mais antigo (0.1.0, 6 tabelas) e o mais novo na versão 1.0 e comparei tabela por tabela | ✅ integridade ok, nenhuma linha perdida, o antigo foi atualizado para 30 tabelas |
| _a fazer_ | Mac, Docker (`make restore`) | o João repete o mesmo roteiro depois do primeiro `make deploy` | |
