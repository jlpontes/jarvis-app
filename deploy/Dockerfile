# Imagem única do Jarvis: o web compilado + a API Python, numa porta só (8000).
# Build a partir da raiz do repositório:  docker build -f deploy/Dockerfile .
# (Normalmente via `make deploy`, que usa o docker-compose.yml desta pasta.)

# 1) Web: compila o React em /web/dist.
FROM node:26-trixie-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2) Dependências Python: um virtualenv em /app/.venv, instalado pelo uv a partir do uv.lock.
FROM python:3.15-slim-trixie AS python-deps
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
# Primeiro só as dependências (camada em cache enquanto o uv.lock não mudar)...
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# ...depois o código do Jarvis, instalado como pacote (não editável).
COPY server/src ./src
RUN uv sync --locked --no-dev --no-editable

# 3) Imagem final: só o Python, o virtualenv e o web compilado. Sem uv, sem Node, sem root.
FROM python:3.15-slim-trixie
RUN useradd --system --uid 10001 --create-home --home-dir /home/jarvis jarvis \
 && mkdir -p /data /backups \
 && chown jarvis:jarvis /data /backups
COPY --from=python-deps /app/.venv /app/.venv
COPY --from=web /web/dist /app/web
COPY --chmod=755 deploy/backup.sh /app/backup.sh

ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    JARVIS_ENV=production \
    JARVIS_DATA_DIR=/data \
    JARVIS_BACKUP_DIR=/backups \
    JARVIS_WEB_DIR=/app/web

USER jarvis
WORKDIR /home/jarvis
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]

CMD ["uvicorn", "jarvis.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
