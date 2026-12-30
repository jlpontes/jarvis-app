#!/bin/bash
# Instala (ou atualiza) o Jarvis neste Mac, sem Docker: ele inicia junto com a sessão.
#
# Por que copiar para ~/.jarvis-app em vez de rodar daqui? O macOS não deixa programas iniciados
# pelo sistema lerem a pasta Documentos, e assim mexer no código não derruba o Jarvis em uso.
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
home="$HOME/.jarvis-app"
app="$home/app"
env_file="$home/production.env"
logs="$HOME/Library/Logs/Jarvis"
port="${JARVIS_PORT:-8700}"
mac_bin="${JARVIS_MAC_BUILD:-$repo/../Jarvis/build/release/apps/mac/jarvis-mac}"

umask 077
mkdir -p "$home/bin" "$app" "$logs" "$HOME/Jarvis-entrada"

echo "1/5 Compilando o app web"
(cd "$repo/web" && npm run build >/dev/null)

# Versão nova pode mudar o formato do banco: guarda um backup antes, com o programa antigo.
new_version="$(sed -n 's/^version = "\(.*\)"/\1/p' "$repo/server/pyproject.toml")"
old_version="$("$app/venv/bin/python" -c 'from importlib.metadata import version; print(version("jarvis"))' 2>/dev/null || true)"
if [ -f "$home/jarvis.db" ] && [ "$old_version" != "$new_version" ]; then
  echo "    Atualizando de ${old_version:-versão desconhecida} para $new_version"
  "$home/bin/jarvis" backup
fi

echo "2/5 Instalando o servidor"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
(
  cd "$repo/server"
  uv export --quiet --frozen --no-dev --extra voz --no-emit-project -o "$work/requirements.txt"
  uv build --quiet --wheel -o "$work"
  uv venv --quiet --python "$(cat .python-version)" "$work/check" # falha aqui se faltar o Python
)
uv venv --quiet --clear --python "$(cat "$repo/server/.python-version")" "$app/venv"
uv pip install --quiet --python "$app/venv/bin/python" -r "$work/requirements.txt" "$work"/*.whl
rm -rf "$app/web"
cp -R "$repo/web/dist" "$app/web"

if [ -x "$mac_bin" ]; then
  install -m 700 "$mac_bin" "$home/bin/jarvis-mac"
  "$repo/deploy/mac/build_notifier.sh" "$home/Jarvis.app" "$port"
else
  echo "    Aviso: jarvis-mac não encontrado; o Jarvis fica sem as mãos no Mac (veja o runbook)."
fi

# Voz: o Whisper roda aqui mesmo. O arquivo (574 MB) é baixado uma vez e conferido.
voice="$home/models/ggml-large-v3-turbo-q5_0.bin"
voice_sha="394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"
if [ ! -f "$voice" ]; then
  echo "    Baixando o modelo de voz (574 MB, só na primeira vez)"
  mkdir -p "$home/models"
  if curl -fL --retry 3 --progress-bar -o "$voice.part" \
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/$(basename "$voice")" &&
    echo "$voice_sha  $voice.part" | shasum -a 256 -c - >/dev/null; then
    mv "$voice.part" "$voice"
  else
    rm -f "$voice.part"
    echo "    Aviso: o modelo de voz não baixou direito. O resto funciona; rode de novo para tentar."
  fi
fi

echo "3/5 Conferindo a configuração"
if [ ! -f "$env_file" ]; then
  random() { "$app/venv/bin/python" -c "import secrets; print(secrets.token_urlsafe(32))"; }
  {
    echo "# Configuração do Jarvis instalado neste Mac. Tem segredos: não compartilhe."
    echo "JARVIS_ENV=production"
    echo "JARVIS_DATA_DIR=$home"
    echo "JARVIS_WEB_DIR=$app/web"
    echo "JARVIS_BACKUP_DIR=$HOME/Jarvis-backups"
    echo "# O app abre em http://localhost, sem sair do Mac. Com HTTPS (Tailscale), mude para true."
    echo "JARVIS_COOKIE_SECURE=false"
    echo "JARVIS_AI_MODEL=${JARVIS_AI_MODEL:-}"
    echo "JARVIS_OWNER_NAME=${JARVIS_OWNER_NAME:-}"
    echo "JARVIS_PASSWORD='$(random)'"
    echo "JARVIS_API_TOKEN='$(random)'"
    echo "JARVIS_SECRET_KEY='$(random)'"
  } >"$env_file"
  echo "    Criei $env_file com uma senha sorteada. Escolha a sua com: make senha"
fi

# Busca pelo sentido: um modelo pequeno do Ollama (622 MB), só para quem já usa a conversa.
if grep -q '^JARVIS_AI_MODEL=.' "$env_file" && command -v ollama >/dev/null &&
  models="$(ollama list 2>/dev/null)" && ! grep -q '^embeddinggemma' <<<"$models"; then
  echo "    Baixando o modelo da busca pelo sentido (622 MB, só na primeira vez)"
  ollama pull embeddinggemma >/dev/null 2>&1 ||
    echo "    Aviso: ele não baixou. A busca continua por palavras; rode de novo para tentar."
fi

# O comando `jarvis` da versão instalada (backup, restore, tarefas...).
cat >"$home/bin/jarvis" <<EOF
#!/bin/sh
export JARVIS_ENV_FILE="$env_file"
exec "$app/venv/bin/jarvis" "\$@"
EOF
chmod 700 "$home/bin/jarvis"

echo "4/5 Ligando o início automático"
"$app/venv/bin/python" "$repo/deploy/mac/launch_agents.py" install "$port"

echo "5/5 Esperando o Jarvis responder"
for _ in $(seq 1 40); do
  if curl -fsS -m 2 "http://127.0.0.1:$port/api/health" 2>/dev/null; then
    echo
    "$home/bin/jarvis" backup --daily # na primeira vez, o serviço de backup sobe antes do banco
    echo "Pronto: http://localhost:$port"
    exit 0
  fi
  sleep 0.5
done
echo "O Jarvis não respondeu. Últimas linhas do log:" >&2
tail -20 "$logs/jarvis.log" >&2
exit 1
