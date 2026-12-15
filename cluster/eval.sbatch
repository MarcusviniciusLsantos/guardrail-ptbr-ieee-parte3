#!/usr/bin/env bash
# Avaliação (sem treino) com o avaliador unificado, em EN e PT-BR. Submeta por cluster/submit.sh:
#
#   cluster/submit.sh eval RUN_ID MODEL_NAME [CHECKPOINT.pth]
# Exemplos:
#   cluster/submit.sh eval baseline_piguard_hf__eval leolee99/PIGuard
#   cluster/submit.sh eval reeval__zero_pt_gemma__nov01 microsoft/deberta-v3-base \
#          ~/PIGuard/outputs/scratch_gemma/gemma_ptbr/training/best_model.pth
# Conjuntos avaliados: EVAL_SETS (padrão: en e ptbr_gemma). Escopo: REPORT (padrão: gemma-ptbr).
#SBATCH --job-name=guard-eval
#SBATCH --partition=short-complex
#SBATCH --qos=complex
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --gpus=1
#SBATCH --output=log/slurm-%j.out
#SBATCH --error=log/slurm-%j.err
set -euo pipefail
# Raiz do projeto (ver cluster/_root.sh, achado A22)
for PROJECT_DIR in "${PROJECT_DIR:-}" "${SLURM_SUBMIT_DIR:-}" \
    "$(dirname "$(scontrol show job "${SLURM_JOB_ID:-x}" 2>/dev/null | sed -n 's/^ *Command=\([^ ]*\).*/\1/p')")/.."; do
    [[ -f "$PROJECT_DIR/cluster/_root.sh" ]] && break; done
source "$PROJECT_DIR/cluster/_root.sh" || { echo "ERRO: raiz do projeto não encontrada; use cluster/submit.sh" >&2; exit 2; }

RUN_ID=${1:?RUN_ID}; MODEL_NAME=${2:?MODEL_NAME}; CHECKPOINT=${3:-}
EVAL_SETS=${EVAL_SETS:-"en=data/benchmarks/en ptbr=data/benchmarks/ptbr_gemma"}
REPORT=${REPORT:-gemma-ptbr}   # escopo; use REPORT=ptbr-v1-ago2026 etc. para outros relatórios
RUN_DIR="results/runs/$RUN_ID"
trap 'copy_job_logs "$RUN_DIR" "slurm-eval-${SLURM_JOB_ID:-x}"' EXIT

source cluster/_env.sh "${VENV:-venv_guardrail}" "${REQ:-requirements/guard.txt}"
SET_ARGS=(); for s in $EVAL_SETS; do SET_ARGS+=(--set "$s"); done
python src/guard/evaluate.py --model-name "$MODEL_NAME" ${CHECKPOINT:+--checkpoint "$CHECKPOINT"} \
    --run-dir "$RUN_DIR" "${SET_ARGS[@]}" --report "$REPORT"
