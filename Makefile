# Jarvis App: atalhos do dia a dia. Rode `make help` para ver a lista.
.DEFAULT_GOAL := help
SHELL := /bin/bash
HOST ?= 127.0.0.1
PORT ?= 8000
COMPOSE := docker compose -f deploy/docker-compose.yml

.PHONY: help setup dev test contract lint format types types-check build start clean \
	install uninstall senha agenda copia restaurar install-logs deploy stop logs backup restore

help: ## Mostra esta ajuda
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-12s %s\n", $$1, $$2}'

setup: ## Instala as dependências (Python e Node) e cria o .env de desenvolvimento
	@test -f .env || (cp .env.example .env && echo "Criei o .env a partir do .env.example (valores só para dev).")
	cd server && uv sync
	cd web && npm ci
	cd web/tools/openapi && npm ci
	cd web && npx playwright install chromium

dev: ## API em :8000 e web em :5173, com reload (Ctrl+C para os dois)
	@trap 'kill 0' INT TERM EXIT; \
	(cd server && uv run uvicorn jarvis.api.main:app --reload --host 127.0.0.1 --port 8000) & \
	(cd web && npm run dev) & \
	wait

test: ## pytest (unidade + contrato) + vitest + Playwright (smoke a 375 px)
	cd server && uv run pytest
	cd web && npm test
	cd web && npm run e2e

contract: ## Só a suíte de contrato. Outro servidor: make contract URL=http://... PASSWORD=...
	cd server && JARVIS_CONTRACT_URL="$(URL)" JARVIS_CONTRACT_PASSWORD="$(PASSWORD)" \
	  JARVIS_CONTRACT_TOKEN="$(TOKEN)" uv run pytest tests/contract

lint: ## ruff, pyright, oxlint, tsc
	cd server && uv run ruff check . ../deploy ../web/e2e && uv run ruff format --check . ../deploy ../web/e2e && uv run pyright
	cd web && npm run lint && npm run typecheck

format: ## Formata o código Python
	cd server && uv run ruff format . && uv run ruff check --fix .

types: ## Regenera web/src/api/schema.d.ts a partir do OpenAPI da API
	cd server && uv run python scripts/dump_openapi.py ../web/tools/openapi/openapi.json
	cd web/tools/openapi && ./node_modules/.bin/openapi-typescript openapi.json -o ../../src/api/schema.d.ts

types-check: types ## Falha se os tipos gerados estiverem desatualizados (usado no CI)
	@git diff --exit-code -- web/src/api/schema.d.ts || \
	  (echo "schema.d.ts desatualizado: rode 'make types' e faça commit." && exit 1)

build: ## Compila o web em web/dist (a pasta que a API serve)
	cd web && npm run build

start: build ## Modo produção: API + web numa porta só (http://$(HOST):$(PORT))
	cd server && JARVIS_ENV=production uv run uvicorn jarvis.api.main:app --host $(HOST) --port $(PORT)

install: ## Instala ou atualiza o Jarvis neste Mac (inicia sozinho, sem Docker)
	./deploy/mac/install.sh

uninstall: ## Desliga o Jarvis deste Mac (os dados ficam)
	cd server && uv run python ../deploy/mac/launch_agents.py uninstall

senha: ## Escolhe a senha do Jarvis instalado
	cd server && uv run python ../deploy/mac/set_password.py && uv run python ../deploy/mac/launch_agents.py restart

agenda: ## Assina um calendário (Google, iCloud) no Jarvis instalado, só leitura
	cd server && uv run python ../deploy/mac/set_calendar.py && uv run python ../deploy/mac/launch_agents.py restart

copia: ## Liga a cópia cifrada diária, fora deste Mac (disco externo ou pasta de nuvem)
	cd server && uv run python ../deploy/mac/set_copy.py

restaurar: ## Volta o Jarvis instalado para um backup (lista, ou ARQUIVO=~/Downloads/x.jarvis)
	cd server && uv run python ../deploy/mac/restore.py $(if $(ARQUIVO),"$(ARQUIVO)")

install-logs: ## Logs do Jarvis instalado, acompanhando (Ctrl+C sai)
	tail -n 100 -f ~/Library/Logs/Jarvis/jarvis.log

deploy: ## Produção no Docker: (re)constrói a imagem e sobe (precisa de deploy/.env)
	@test -f deploy/.env || (echo "Falta deploy/.env: copie deploy/.env.example e troque os segredos." && exit 1)
	$(COMPOSE) up -d --build
	@$(COMPOSE) ps

stop: ## Para o Jarvis do Docker (os dados ficam no volume)
	$(COMPOSE) stop

logs: ## Últimos logs do Docker, acompanhando (Ctrl+C sai)
	$(COMPOSE) logs --tail=100 -f

backup: ## Grava um backup agora (Docker), além do diário automático
	$(COMPOSE) exec jarvis /app/backup.sh

restore: ## Restaura um backup (Docker): make restore FILE=jarvis-AAAA-MM-DD-HHMMSS.db
	@test -n "$(FILE)" || (echo "Uso: make restore FILE=jarvis-AAAA-MM-DD-HHMMSS.db (veja a pasta de backups)" && exit 1)
	$(COMPOSE) stop jarvis backup
	$(COMPOSE) run --rm --no-deps jarvis jarvis restore "/backups/$(notdir $(FILE))"
	$(COMPOSE) start jarvis backup

clean: ## Remove builds e caches
	rm -rf web/dist web/node_modules/.tmp server/.pytest_cache server/.ruff_cache
