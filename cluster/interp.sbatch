#!/usr/bin/env bash
# E17 (interp-ptbr): extração de representações, Integrated Gradients e alinhamento de palavras.
# Submeta por cluster/submit.sh:
#
#   cluster/submit.sh --array=0-7 interp           # um modelo por tarefa (índice em configs/interp/modelos.yaml)
#   cluster/submit.sh --array=0-7 interp --so-ig   # só IG da semente representativa (reaproveita hidden__*.npz)
#   cluster/submit.sh interp --alinhar             # alinhamento EN<->PT (uma vez só)
#   cluster/submit.sh interp --model zero_mix --limit 3   # smoke (saída em results/interp/_smoke/)
#   INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp   # fase 2b
#
# Sem argumentos e dentro de um array, usa --model-index $SLURM_ARRAY_TASK_ID.
# Saídas: results/interp/_grande/ (fora do git). Venv próprio: venv_interp (requirements/interp.txt).
#SBATCH --job-name=guard-interp
#SBATCH --partition=short-complex
#SBATCH --qos=complex
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --gpus=1
#SBATCH --output=log/slurm-%j.out
#SBATCH --error=log/slurm-%j.err
set -euo pipefail
# INTERP_SCRIPT (não SCRIPT): o submit.sh usa uma variável SCRIPT própria e sobrescrevia esta (job 31046, 16/11).
# Raiz do projeto (ver cluster/_root.sh, achado A22)
for PROJECT_DIR in "${PROJECT_DIR:-}" "${SLURM_SUBMIT_DIR:-}" \
    "$(dirname "$(scontrol show job "${SLURM_JOB_ID:-x}" 2>/dev/null | sed -n 's/^ *Command=\([^ ]*\).*/\1/p')")/.."; do
    [[ -f "$PROJECT_DIR/cluster/_root.sh" ]] && break; done
source "$PROJECT_DIR/cluster/_root.sh" || { echo "ERRO: raiz do projeto não encontrada; use cluster/submit.sh" >&2; exit 2; }
trap 'copy_job_logs "results/interp/_grande/logs" "slurm-${SLURM_JOB_ID:-x}"' EXIT

source cluster/_env.sh "${VENV:-venv_interp}" "${REQ:-requirements/interp.txt}"
ARGS=("$@")
# dentro de um array (e sem --model explícito), cada tarefa processa o modelo de índice SLURM_ARRAY_TASK_ID
if [[ -n "${SLURM_ARRAY_TASK_ID:-}" && -z "${INTERP_SCRIPT:-}" && " ${ARGS[*]} " != *" --model "* ]]; then
    ARGS+=(--model-index "$SLURM_ARRAY_TASK_ID")
fi
python "${INTERP_SCRIPT:-src/interp/extrair.py}" "${ARGS[@]}"
