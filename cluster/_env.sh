#!/usr/bin/env bash
# Ambiente comum aos jobs do Apuana. Usado pelos .sbatch, depois de resolverem a raiz do projeto:
#
#   source "$PROJECT_DIR/cluster/_env.sh" [VENV] [REQUIREMENTS]
#
# Padrões: VENV=venv_guardrail, REQUIREMENTS=requirements/guard.txt (os guards usam venv_guards e
# requirements/guards.txt). Variáveis opcionais:
#   ALLOW_CPU=1      não aborta se a GPU não estiver visível (padrão: aborta; ver achado A20)
#   HF_OFFLINE=1     roda o Hugging Face offline (só cache). Padrão: online. Valores herdados do
#                    .env ou do shell do login (HF_HUB_OFFLINE=1 do projeto de tradução) são ignorados
#                    — foi isso que derrubou o job 19125 (achado A21).
set -euo pipefail
ENV_NAME=${1:-venv_guardrail}
REQ_FILE=${2:-requirements/guard.txt}

# A raiz vem do .sbatch (cluster_root); fora do Slurm, a pasta acima deste arquivo.
PROJECT_DIR=${PROJECT_DIR:-"$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"}
cd "$PROJECT_DIR"
mkdir -p "$PROJECT_DIR/log" "$PROJECT_DIR/results/runs" "$HOME/doc"

if [[ -f .env ]]; then  # HF_TOKEN etc. Nunca versionado; enviado pelo sync.sh.
    set -a; source .env; set +a; chmod 600 .env
fi
# Offline só quando pedido explicitamente neste job (HF_OFFLINE=1).
if [[ "${HF_OFFLINE:-0}" == "1" ]]; then
    export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
else
    export HF_HUB_OFFLINE=0 TRANSFORMERS_OFFLINE=0
fi
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
export CHECKPOINT_ROOT="${CHECKPOINT_ROOT:-$HOME/guardrail-checkpoints}"
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
export PYTORCH_ALLOC_CONF="${PYTORCH_ALLOC_CONF:-${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}}"
unset PYTORCH_CUDA_ALLOC_CONF  # nome antigo; o torch 2.9 avisa que está obsoleto
# O .git não é sincronizado; o commit local vai num arquivo gerado pelo sync.sh.
[[ -f .git_commit ]] && export GIT_COMMIT="$(cat .git_commit)"

# Temporários no home (NFS, 17 TB livres), não no /tmp local do nó: o /tmp do cluster-node6 encheu e o pip
# falhou com "No space left on device" ao montar o venv_interp (jobs 31040/31041, 15/11).
export TMPDIR="$HOME/.cache/tmp_jobs/${SLURM_JOB_ID:-local}"
mkdir -p "$TMPDIR"
find "$HOME/.cache/tmp_jobs" -mindepth 1 -maxdepth 1 -mtime +3 -exec rm -rf {} + 2>/dev/null || true

VENV_PATH="$HOME/doc/$ENV_NAME"
[[ -d "$VENV_PATH" ]] || python3 -m venv "$VENV_PATH"
source "$VENV_PATH/bin/activate"
python -m pip install -q --upgrade pip
python -m pip install -q -r "$REQ_FILE"

echo "== job=${SLURM_JOB_ID:-local} array=${SLURM_ARRAY_JOB_ID:-}${SLURM_ARRAY_TASK_ID:+_$SLURM_ARRAY_TASK_ID}" \
     "host=$(hostname) commit=${GIT_COMMIT:-?} venv=$ENV_NAME dir=$PROJECT_DIR hf_offline=$HF_HUB_OFFLINE"
nvidia-smi --query-gpu=name,memory.total --format=csv || true

# Falha cedo se o torch não enxerga a GPU. O job 19158 seguiu em CPU por 39 h ("CUDA unknown error")
# até o nó cair (achado A20). Com REQUIRE_GPU=1 o train.py também se recusa a rodar em CPU.
if [[ "${ALLOW_CPU:-0}" != "1" && -n "${SLURM_JOB_ID:-}" ]]; then
    export REQUIRE_GPU=1
    python - <<'PY' || { echo "ERRO: torch não enxerga a GPU neste nó ($(hostname)); job abortado. Resubmeta (ALLOW_CPU=1 para forçar CPU)." >&2; exit 3; }
import sys, torch
ok = torch.cuda.is_available()
print(f"== torch {torch.__version__} cuda_disponível={ok}" + (f" gpu={torch.cuda.get_device_name(0)}" if ok else ""))
sys.exit(0 if ok else 1)
PY
fi
