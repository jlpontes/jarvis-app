#!/usr/bin/env bash
# Sobe a API em modo produção (servindo o web compilado) com um banco temporário.
# Usado só pelo Playwright: nunca toca ~/.jarvis-app.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
data_dir="$(mktemp -d "${TMPDIR:-/tmp}/jarvis-e2e.XXXXXX")"
inbox_dir="${TMPDIR:-/tmp}/jarvis-e2e-entrada-${E2E_PORT:-8765}"
rm -rf "$inbox_dir"
mkdir -p "$inbox_dir"
fake_pid=""
trap 'rm -rf "$data_dir" "$inbox_dir"; [ -z "$fake_pid" ] || kill "$fake_pid" 2>/dev/null || true' EXIT

cd "$here/.."
[ -n "${E2E_BUILT:-}" ] || npm run build >/dev/null # E2E_BUILT=1: já compilado, para rodar partes ao mesmo tempo

cd "$here/../../server"
export JARVIS_ENV=production
export JARVIS_DATA_DIR="$data_dir"
export JARVIS_PASSWORD="senha-do-teste-e2e"
export JARVIS_API_TOKEN="token-do-teste-e2e-123"
export JARVIS_SECRET_KEY="chave-do-teste-e2e-123"
export JARVIS_CDI=false # sem rede nos testes
# O teste deixa arquivos nela; nunca a ~/Jarvis-entrada de verdade.
export JARVIS_INBOX_DIR="$inbox_dir"
export JARVIS_MAC_BIN="$data_dir/sem-maos"
export FAKE_OLLAMA_PORT="$((${E2E_PORT:-8765} + 1))"
export JARVIS_AI_MODEL="ia-de-mentira"
export JARVIS_AI_URL="http://127.0.0.1:$FAKE_OLLAMA_PORT"
uv run python "$here/fake_ollama.py" &
fake_pid=$!
uv run uvicorn jarvis.api.main:app --host 127.0.0.1 --port "${E2E_PORT:-8765}"
