#!/usr/bin/env bash
# ==============================================================================
# Apuana CIn/UFPE — job Slurm para tradução PIGuard/Qwen
#
# Uso, já no cluster e na raiz do projeto:
#   sbatch cluster/submit_job.sh [NOME_DO_VENV]
# ============================================================================== 

#SBATCH --job-name=piguard_qwen_translate
#SBATCH --partition=short-complex
#SBATCH --qos=complex
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=120G
#SBATCH --gpus=1
# A pasta log/ precisa existir no momento do sbatch; ela é versionada vazia
# por meio de log/.gitkeep e sincronizada pelo cluster/sync.sh.
#SBATCH --output=log/slurm-%j.out
#SBATCH --error=log/slurm-%j.err
#SBATCH --mail-type=BEGIN,END,FAIL

set -euo pipefail

ENV_NAME=${1:-venv_piguard}
PROJECT_DIR=${SLURM_SUBMIT_DIR:-"$(cd "$(dirname "$0")/.." && pwd)"}
VENV_PATH="$HOME/doc/$ENV_NAME"

cd "$PROJECT_DIR"

echo "========================================================"
echo "Job ID       : ${SLURM_JOB_ID:-local}"
echo "Projeto      : $PROJECT_DIR"
echo "Nó          : $(hostname)"
echo "GPUs         : ${SLURM_GPUS:-não informado}"
echo "========================================================"

# O arquivo .env é sincronizado separadamente pelo cluster/sync.sh e não deve
# ser versionado. Valores já exportados pelo Slurm têm precedência.
if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
    chmod 600 .env
else
    echo "ERRO: .env ausente. Crie-o localmente e execute cluster/sync.sh push."
    exit 1
fi

# Os datasets são sincronizados dentro da pasta do projeto.
export PIGUARD_DATASETS_ROOT="${PIGUARD_DATASETS_ROOT:-$PROJECT_DIR/dataset}"
export PIGUARD_OUTPUT_ROOT="${PIGUARD_OUTPUT_ROOT:-$HOME/piguard-qwen-translation-output}"
export PIGUARD_HF_HOME="${PIGUARD_HF_HOME:-$HOME/.cache/huggingface}"
export HF_HOME="$PIGUARD_HF_HOME"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
export TOKENIZERS_PARALLELISM=false
export MODEL="${MODEL:-Qwen/Qwen3.8-27B}"
export MODEL_PATH="${MODEL_PATH:-$HOME/piguard-models/Qwen3.8-27B}"
export DOWNLOAD_MODEL="${DOWNLOAD_MODEL:-1}"
export HF_HUB_OFFLINE=0
export VLLM_PORT="${VLLM_PORT:-8000}"
export BASE_URL="${BASE_URL:-http://127.0.0.1:${VLLM_PORT}/v1}"
export VLLM_TP_SIZE="${VLLM_TP_SIZE:-${SLURM_GPUS:-1}}"
export CONCURRENCY="${CONCURRENCY:-8}"
export MAX_ATTEMPTS="${MAX_ATTEMPTS:-3}"
mkdir -p "$PIGUARD_OUTPUT_ROOT" "$PIGUARD_HF_HOME"

PYTHON_BIN=$(command -v python3)
mkdir -p "$HOME/doc"
if [[ ! -d "$VENV_PATH" ]]; then
    "$PYTHON_BIN" -m venv "$VENV_PATH"
fi
source "$VENV_PATH/bin/activate"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo ">> Dataset : $PIGUARD_DATASETS_ROOT"
echo ">> Saída   : $PIGUARD_OUTPUT_ROOT"
echo ">> Python  : $(python --version)"
echo ">> Dataset debug: user=$(id -un) host=$(hostname)"
echo ">> Dataset debug: configured=$PIGUARD_DATASETS_ROOT"
echo ">> Dataset debug: realpath=$(readlink -f "$PIGUARD_DATASETS_ROOT" 2>&1 || true)"
ls -ld "$PIGUARD_DATASETS_ROOT" 2>&1
find "$PIGUARD_DATASETS_ROOT" -maxdepth 1 -type f -printf '%f\n' | sort
nvidia-smi || true

python "$PROJECT_DIR/scripts/inventory_dataset.py" "$PIGUARD_DATASETS_ROOT" \
    | tee "$PIGUARD_OUTPUT_ROOT/input_manifest.json"

if [[ "${START_VLLM:-1}" == "1" ]]; then
    if [[ "$DOWNLOAD_MODEL" == "1" && ! -f "$MODEL_PATH/config.json" ]]; then
        echo ">> Modelo ausente; baixando $MODEL do Hugging Face para $MODEL_PATH"
        python "$PROJECT_DIR/cluster/download_model.py" \
            --repo-id "$MODEL" \
            --output-dir "$MODEL_PATH"
    fi
    if [[ ! -f "$MODEL_PATH/config.json" ]]; then
        echo "ERRO: modelo não encontrado em $MODEL_PATH" >&2
        echo "Execute antes: sbatch cluster/download_model_job.sh" >&2
        echo "Ou defina DOWNLOAD_MODEL=1 para baixar neste job." >&2
        exit 1
    fi
    export HF_HUB_OFFLINE=1
    echo ">> Modelo local: $MODEL_PATH"
    echo ">> Arquivos do modelo: $(find "$MODEL_PATH" -maxdepth 1 -type f | wc -l)"
    vllm serve "$MODEL_PATH" \
        --served-model-name "$MODEL" \
        --host 127.0.0.1 \
        --port "$VLLM_PORT" \
        --tensor-parallel-size "$VLLM_TP_SIZE" \
        --trust-remote-code \
        > "$PIGUARD_OUTPUT_ROOT/vllm.log" 2>&1 &
    VLLM_PID=$!
    trap 'kill "$VLLM_PID" 2>/dev/null || true; wait "$VLLM_PID" 2>/dev/null || true' EXIT

    for attempt in $(seq 1 360); do
        if ! kill -0 "$VLLM_PID" 2>/dev/null; then
            echo "ERRO: vLLM encerrou antes de abrir $BASE_URL" >&2
            echo "----- vllm.log -----" >&2
            tail -n 120 "$PIGUARD_OUTPUT_ROOT/vllm.log" >&2 || true
            exit 1
        fi
        if curl --fail --silent "$BASE_URL/models" >/dev/null; then
            break
        fi
        if [[ "$attempt" == "360" ]]; then
            echo "ERRO: vLLM não respondeu em $BASE_URL após 30 minutos" >&2
            echo "----- vllm.log -----" >&2
            tail -n 120 "$PIGUARD_OUTPUT_ROOT/vllm.log" >&2 || true
            exit 1
        fi
        sleep 5
    done
fi

BASE_URL="$BASE_URL" MODEL="$MODEL" python - <<'PY'
import json
import os
import urllib.request

url = os.environ["BASE_URL"].rstrip("/") + "/models"
with urllib.request.urlopen(url, timeout=30) as response:
    models = {item.get("id") for item in json.load(response).get("data", [])}
expected = os.environ["MODEL"]
if expected not in models:
    raise SystemExit(f"Modelo esperado {expected!r} não exposto; disponíveis: {sorted(models)}")
print(f"Modelo validado: {expected}")
PY

python "$PROJECT_DIR/scripts/translate.py" \
    --source-dir "$PIGUARD_DATASETS_ROOT" \
    --output-dir "$PIGUARD_OUTPUT_ROOT" \
    --model "$MODEL" \
    --base-url "$BASE_URL" \
    --concurrency "$CONCURRENCY" \
    --max-attempts "$MAX_ATTEMPTS"
