#!/usr/bin/env bash
# ==============================================================================
# Sincronização deste projeto com o cluster Apuana via rsync.
#
# Uso:
#   ./cluster/sync.sh push [LOGIN]
#   ./cluster/sync.sh model-push [LOGIN]
#   ./cluster/sync.sh pull [LOGIN]
#   ./cluster/sync.sh results [LOGIN]
# ============================================================================== 

set -euo pipefail

CLUSTER_HOST="slurm-client1.cin.ufpe.br"
REMOTE_BASE="~"
PROJECT_NAME="PIGuard-erick"
BWLIMIT=5000
REMOTE_OUTPUT_ROOT="${REMOTE_OUTPUT_ROOT:-~/piguard-qwen-translation-output}"
LOCAL_MODEL_ROOT="${LOCAL_MODEL_ROOT:-models/Qwen3.8-27B}"
REMOTE_MODEL_ROOT="${REMOTE_MODEL_ROOT:-~/piguard-models/Qwen3.8-27B}"

LOGIN=${2:-"${APUANA_LOGIN:-$USER}"}
REMOTE="${LOGIN}@${CLUSTER_HOST}:${REMOTE_BASE}/${PROJECT_NAME}"

EXCLUDES=(
    "--exclude=.git/"
    "--exclude=.venv/"
    "--exclude=venv_*/"
    "--exclude=__pycache__/"
    "--exclude=*.pyc"
    "--exclude=*.egg-info/"
    "--exclude=.DS_Store"
    "--exclude=outputs/"
    "--exclude=logs/"
    "--include=log/.gitkeep"
    "--exclude=log/*"
    "--exclude=data/"
    "--exclude=piguard_venv/"
    "--exclude=models/"
)

push() {
    echo "Enviando projeto e .env para ${REMOTE} ..."
    # .env é incluído intencionalmente para o job; ele continua ignorado pelo Git.
    rsync --bwlimit="$BWLIMIT" -azP --include=".env" "${EXCLUDES[@]}" ./ "$REMOTE/"
}

model_push() {
    if [[ ! -f "$LOCAL_MODEL_ROOT/config.json" ]]; then
        echo "ERRO: modelo local não encontrado em $LOCAL_MODEL_ROOT" >&2
        echo "Execute: python cluster/download_model.py" >&2
        exit 1
    fi
    echo "Enviando modelo de $LOCAL_MODEL_ROOT para $LOGIN@$CLUSTER_HOST:$REMOTE_MODEL_ROOT ..."
    rsync --bwlimit="$BWLIMIT" -azP --delete \
        "$LOCAL_MODEL_ROOT/" "$LOGIN@$CLUSTER_HOST:$REMOTE_MODEL_ROOT/"
}

pull() {
    echo "Baixando projeto de ${REMOTE} ..."
    rsync --bwlimit="$BWLIMIT" -azP "$REMOTE/" ./
}

pull_results() {
    mkdir -p outputs log
    echo "Baixando artefatos de ${REMOTE} ..."
    rsync --bwlimit="$BWLIMIT" -azP "$REMOTE/outputs/" ./outputs/ || true
    rsync --bwlimit="$BWLIMIT" -azP \
        --include="slurm-*.out" --include="slurm-*.err" --exclude="*" \
        "$REMOTE/log/" ./log/
    rsync --bwlimit="$BWLIMIT" -azP \
        "$LOGIN@$CLUSTER_HOST:$REMOTE_OUTPUT_ROOT/" ./outputs/translation/ || true
}

case "${1:-push}" in
    push) push ;;
    model-push) model_push ;;
    pull) pull ;;
    results) pull_results ;;
    *)
        echo "Uso: $0 {push|model-push|pull|results} [LOGIN_CLUSTER]"
        exit 1
        ;;
esac
