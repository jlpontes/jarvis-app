#!/bin/sh
# Backup consistente do banco do Jarvis (API de backup do SQLite, não uma cópia do arquivo).
# Roda dentro do container; quem faz o trabalho é `jarvis backup` (server/src/jarvis/core/backup.py).
#
#   backup.sh          um backup agora
#   backup.sh --loop   para sempre: a cada hora garante o backup do dia (serviço `backup` do compose)
set -eu

keep="${JARVIS_BACKUP_KEEP:-14}"

if [ "${1:-}" = "--loop" ]; then
  echo "Backup diário ligado: confere a cada hora, mantém $keep dias e um por mês em ${JARVIS_BACKUP_DIR:-?}."
  while true; do
    jarvis backup --daily --keep "$keep" || echo "ERRO: o backup falhou; tento de novo em 1 hora." >&2
    sleep 3600
  done
fi

exec jarvis backup --keep "$keep"
