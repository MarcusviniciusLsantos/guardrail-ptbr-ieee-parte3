#!/usr/bin/env bash
#SBATCH --job-name=piguard-qwen-download
#SBATCH --partition=short-complex
#SBATCH --qos=complex
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --gpus=0
#SBATCH --time=2-00:00:00
#SBATCH --output=log/download-%j.out
#SBATCH --error=log/download-%j.err

set -euo pipefail

ENV_NAME=${1:-venv_piguard}
PROJECT_DIR=${SLURM_SUBMIT_DIR:-"$(cd "$(dirname "$0")/.." && pwd)"}
VENV_PATH="$HOME/doc/$ENV_NAME"
MODEL=${MODEL:-Qwen/Qwen3.8-27B}
MODEL_PATH=${MODEL_PATH:-$HOME/piguard-models/Qwen3.8-27B}
DOWNLOAD_WORKERS=${DOWNLOAD_WORKERS:-2}
DOWNLOAD_TIMEOUT=${DOWNLOAD_TIMEOUT:-60}

cd "$PROJECT_DIR"
if [[ ! -f .env ]]; then
    echo "ERRO: .env ausente" >&2
    exit 1
fi
set -a
source .env
set +a

MODEL=${MODEL:-Qwen/Qwen3.8-27B}
MODEL_PATH=${MODEL_PATH:-$HOME/piguard-models/Qwen3.8-27B}
mkdir -p "$HOME/doc" "$(dirname "$MODEL_PATH")"
if [[ ! -x "$VENV_PATH/bin/python" || ! -f "$VENV_PATH/bin/activate" ]]; then
    echo "ERRO: venv existente e incompleto: $VENV_PATH" >&2
    echo "Corrija ou crie venv_piguard antes de submeter o job." >&2
    exit 1
fi
source "$VENV_PATH/bin/activate"
python -m pip install --upgrade pip
python -m pip install 'huggingface-hub>=0.25.0'

export HF_HUB_OFFLINE=0
export HF_HOME="${PIGUARD_HF_HOME:-$HOME/.cache/huggingface}"
export HUGGINGFACE_HUB_CACHE="$HF_HOME/hub"
mkdir -p "$HF_HOME"

echo ">> Modelo : $MODEL"
echo ">> Destino: $MODEL_PATH"
echo ">> Nó    : $(hostname)"
python "$PROJECT_DIR/cluster/download_model.py" \
    --repo-id "$MODEL" \
    --output-dir "$MODEL_PATH" \
    --max-workers "$DOWNLOAD_WORKERS" \
    --timeout "$DOWNLOAD_TIMEOUT"

test -f "$MODEL_PATH/config.json"
echo ">> Download concluído: $MODEL_PATH"
du -sh "$MODEL_PATH"
