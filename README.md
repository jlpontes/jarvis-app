# Jarvis App

Assistente pessoal que roda no próprio computador: conversa com IA local, tarefas e finanças. É uma API em Python (FastAPI + SQLite) e um app web em
TypeScript (React + Vite), para um usuário só. A arquitetura espelha o projeto C++ do Jarvis
(core → módulos → clientes, `Command` → `Response`). Veja `docs/decisions/0001-python-ts-mvp.md`.

## Usar no Mac

Pré-requisitos (uma vez só):

```bash
brew install uv node ollama
brew services start ollama
ollama pull gemma4:26b          # cerca de 16 GB; pensado para Macs com 32 GB de memória ou mais
```

Depois, na pasta do projeto:

```bash
(cd web && npm ci)
JARVIS_AI_MODEL=gemma4:26b make install
make senha                      # escolha a sua senha
```

Abra **http://localhost:8700**. O Jarvis inicia sozinho com a sessão e faz um backup por dia. Para
ele abrir aplicativos e mudar o volume, compile o `jarvis-mac` do
[Jarvis em C++](https://github.com/jlpontes/jarvis) numa pasta `Jarvis` ao lado desta antes do
`make install`. Detalhes em [`docs/runbook.md`](docs/runbook.md).

Na primeira vez, o macOS pergunta se o Jarvis pode enviar notificações: escolha **Permitir**.

Exemplos de conversa: "me lembra às 15h de ligar pro banco", "me dá o resumo do dia", "gastei 32,50 no almoço", "quanto gastei
com mercado esse mês?", "apaga a tarefa do passaporte" (esta espera o seu ok), "abre o Spotify".

## Desenvolver

Pré-requisitos (uma vez só):

```bash
xcode-select --install          # git e make, se ainda não tiver
brew install uv node            # uv instala o Python certo sozinho (versão em server/.python-version)
```

Depois, dentro da pasta do projeto, são dois comandos:

```bash
make setup    # instala as dependências do Python e do Node
make dev      # API em http://localhost:8000 e web em http://localhost:5173
```

Abra http://localhost:5173, entre com a senha do `.env` e você cai na tela **Tarefas**.
A documentação interativa da API fica em http://localhost:8000/docs.

O `make setup` também baixa o Chromium do Playwright (~150 MB), usado só pelo smoke test do
`make test`.

O `make setup` cria o `.env` a partir do `.env.example`. Em desenvolvimento a senha de login é
`troque-esta-senha`; troque tudo antes de usar de verdade (a API se recusa a subir em produção
com esses valores).

## Usando pelo terminal

```bash
cd server
uv run jarvis help
uv run jarvis tarefas add Comprar pão --due-date 2026-11-20 --priority alta
uv run jarvis tarefas listar            # pendentes; também: todas, hoje
uv run jarvis tarefas feito '#1'        # ou só 1 (no zsh, '#' precisa de aspas)
uv run jarvis tarefas editar 1 --due-date ""   # "" apaga o campo
uv run jarvis import-cpp-tasks          # copia, só lendo, as tarefas de ~/.jarvis/jarvis.db
uv run jarvis backup                    # backup consistente em $JARVIS_DATA_DIR/backups
uv run jarvis restore ARQUIVO.db        # troca o banco pelo backup (guarda o atual antes)
```

O CLI usa o mesmo banco da API (`$JARVIS_DATA_DIR/jarvis.db`).

## Usando pelo `/docs`

1. Abra http://localhost:8000/docs.
2. Em **POST /api/login** → *Try it out* → `{"password": "troque-esta-senha"}` → *Execute*.
   O navegador guarda o cookie.
3. Use qualquer rota de **tarefas** do mesmo jeito.

## Comandos

| Comando | O que faz |
|---|---|
| `make dev` | API (:8000) + web (:5173) com reload. `Ctrl+C` para os dois |
| `make test` | pytest (unidade + contrato) + vitest + Playwright (smoke a 375 px, banco temporário) |
| `make contract` | só a suíte de contrato; contra outro servidor: `make contract URL=... PASSWORD=... TOKEN=...` |
| `make lint` | ruff, pyright, oxlint, `tsc` |
| `make format` | formata o Python com ruff |
| `make types` | regenera `web/src/api/schema.d.ts` a partir do OpenAPI da API |
| `make build` | compila o web em `web/dist` |
| `make start` | modo produção: API + web numa porta só (http://127.0.0.1:8000) |
| `make install` | instala ou atualiza o Jarvis neste Mac (http://localhost:8700) |
| `make senha` | escolhe a senha do Jarvis instalado |
| `make install-logs` / `make uninstall` | logs / desliga (os dados ficam) |
| `make deploy` | produção no Docker: constrói a imagem e sobe o app + backup diário |
| `make stop` / `make logs` | para / mostra os logs do Docker |
| `make backup` | backup agora (Docker) |
| `make restore FILE=...` | restaura um backup (Docker); veja `deploy/RESTORE.md` |

Depois de mudar qualquer modelo ou rota da API, rode `make types` e faça commit do
`schema.d.ts`. O CI falha se o arquivo estiver desatualizado.

## No celular (produção)

O Jarvis chega ao celular pelo Tailscale, com HTTPS e sem ficar exposto na internet. Instalação, atualização, logs e problemas comuns:
**[`docs/runbook.md`](docs/runbook.md)**. Backups e restore: [`deploy/RESTORE.md`](deploy/RESTORE.md).

### Instalar no celular

Com o Tailscale do celular ligado, abra `https://<nome-do-mac>.<sua-tailnet>.ts.net`
(o `tailscale serve status` mostra o endereço) e faça login. Depois:

- **iPhone (Safari):** botão **Compartilhar** → **Adicionar à Tela de Início** → **Adicionar**.
  Tem que ser pelo Safari. O app abre em tela cheia e pede login uma vez, porque não divide os
  cookies com o Safari.
- **Android (Chrome):** menu **⋮** → **Instalar app** (ou **Adicionar à tela inicial**) → **Instalar**.

No Mac, o Chrome também instala (ícone de instalar na barra de endereço), e o Safari tem
**Arquivo → Adicionar ao Dock**.

Versões novas chegam sozinhas: depois de um `make install` (ou `make deploy`), o app se atualiza na próxima vez que
for aberto.

## Estrutura

```
server/   API em Python (uv, FastAPI, Pydantic). Código em server/src/jarvis/
web/      app web (Vite, React, TypeScript, Tailwind, shadcn/ui)
deploy/   mac/ (instalação nativa), Dockerfile, docker-compose.yml, RESTORE.md
docs/     contrato HTTP, decisões (ADRs), notas de cada milestone e o runbook
```

## Configuração

Variáveis de ambiente (ou arquivo `.env` na raiz, que não vai para o Git):

| Variável | Padrão | Para quê |
|---|---|---|
| `JARVIS_ENV` | `development` | `production` faz a API servir também o web compilado |
| `JARVIS_DATA_DIR` | `~/.jarvis-app` | banco SQLite (e backups, se `JARVIS_BACKUP_DIR` não for definido) |
| `JARVIS_BACKUP_DIR` | `$JARVIS_DATA_DIR/backups` | onde `jarvis backup` grava |
| `JARVIS_TZ` | `America/Sao_Paulo` | fuso que define "hoje" e "atrasada" |
| `JARVIS_PASSWORD` | — | senha de login no navegador |
| `JARVIS_API_TOKEN` | — | `Authorization: Bearer ...` para outros clientes |
| `JARVIS_SECRET_KEY` | — | assina o cookie de sessão; trocar desloga todo mundo |
| `JARVIS_AI_MODEL` | — | modelo do Ollama; vazio desliga a conversa |
| `JARVIS_AI_URL` | `http://127.0.0.1:11434` | endereço do Ollama |
| `JARVIS_OWNER_NAME` | — | como o Jarvis chama você |
| `JARVIS_MAC_BIN` | `~/.jarvis-app/bin/jarvis-mac` | programa que age no Mac |
| `JARVIS_NOTIFIER_APP` | `~/.jarvis-app/Jarvis.app` | mini-app que mostra os avisos |
| `JARVIS_NOTICES` | ligado em produção | avisar sozinho na hora marcada |
| `JARVIS_COOKIE_SECURE` | ligado em produção | `false` só para abrir em http://localhost |
| `JARVIS_CPP_DB_PATH` | `~/.jarvis/jarvis.db` | origem do `import-cpp-tasks` |

No Jarvis instalado, a configuração fica em `~/.jarvis-app/production.env`. No Docker, em
`deploy/.env` (veja `deploy/.env.example`). O histórico de versões está no [`CHANGELOG.md`](CHANGELOG.md).

O contrato HTTP completo está em `docs/contract.md`.
