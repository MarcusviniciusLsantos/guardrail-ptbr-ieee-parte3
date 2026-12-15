#!/usr/bin/env bash
# Avaliação em lote (sem treino): várias execuções em sequência num só job/GPU, sempre por
# src/guard/evaluate.py. Submeta por cluster/submit.sh:
#
#   EVAL_SETS='es_gemma=data/benchmarks/es_gemma es_qwen=data/benchmarks/es_qwen' REPORT=es \
#       cluster/submit.sh eval_lote configs/experiments/es/avaliacoes_es.tsv
#
# LISTA (TSV, # = comentário): RUN_ID  MODEL_NAME  CHECKPOINT
#   CHECKPOINT: '-' = pesos públicos do HF; nome sem '/' = ~/guardrail-checkpoints/<nome>/best_model.pth.
# Uma linha que falha é registrada e não interrompe as demais (o job termina com código 1).
# Execuções já completas (metrics_<lang>.json de todos os EVAL_SETS) são puladas: dá para reenviar.
#SBATCH --job-name=guard-eval
#SBATCH --partition=short-simple
#SBATCH --qos=simple
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --gpus=1
#SBATCH --time=04:00:00
#SBATCH --output=log/slurm-%j.out
#SBATCH --error=log/slurm-%j.err
set -euo pipefail
# Raiz do projeto (ver cluster/_root.sh, achado A22)
for PROJECT_DIR in "${PROJECT_DIR:-}" "${SLURM_SUBMIT_DIR:-}" \
    "$(dirname "$(scontrol show job "${SLURM_JOB_ID:-x}" 2>/dev/null | sed -n 's/^ *Command=\([^ ]*\).*/\1/p')")/.."; do
    [[ -f "$PROJECT_DIR/cluster/_root.sh" ]] && break; done
source "$PROJECT_DIR/cluster/_root.sh" || { echo "ERRO: raiz do projeto não encontrada; use cluster/submit.sh" >&2; exit 2; }

LISTA=${1:?arquivo TSV com RUN_ID MODEL_NAME CHECKPOINT}
EVAL_SETS=${EVAL_SETS:?defina EVAL_SETS, ex.: 'es_gemma=data/benchmarks/es_gemma'}
REPORT=${REPORT:?defina REPORT (escopo do relatório)}
CK=${CKPT_ROOT:-$HOME/guardrail-checkpoints}
source cluster/_env.sh "${VENV:-venv_guardrail}" "${REQ:-requirements/guard.txt}"
SET_ARGS=(); LANGS=()
for s in $EVAL_SETS; do SET_ARGS+=(--set "$s"); LANGS+=("${s%%=*}"); done
echo "== job=${SLURM_JOB_ID:-local} host=$(hostname) commit=$(git rev-parse HEAD 2>/dev/null || cat .git_commit 2>/dev/null) lista=$LISTA sets=$EVAL_SETS report=$REPORT"
# ao sair (inclusive por erro), copia o log do job para cada execução da lista que existir
copiar_logs() {
    for r in $(grep -v '^#' "$LISTA" | cut -f1); do
        [[ -d "results/runs/$r" ]] && copy_job_logs "results/runs/$r" "slurm-eval-${SLURM_JOB_ID:-x}"
    done
}
trap copiar_logs EXIT
STATUS=0; N=0
while IFS=$'\t' read -r RUN_ID MODEL_NAME CKPT; do
    [[ -z "$RUN_ID" || "$RUN_ID" == \#* ]] && continue
    RUN_DIR="results/runs/$RUN_ID"
    feito=1; for l in "${LANGS[@]}"; do [[ -f "$RUN_DIR/metrics_$l.json" ]] || feito=0; done
    if [[ $feito == 1 ]]; then echo "-- $RUN_ID: já avaliado, pulando"; continue; fi
    ARGS=(--model-name "$MODEL_NAME" --run-dir "$RUN_DIR" "${SET_ARGS[@]}" --report "$REPORT")
    if [[ "$CKPT" != "-" ]]; then
        [[ "$CKPT" == */* ]] || CKPT="$CK/$CKPT/best_model.pth"
        ARGS+=(--checkpoint "$CKPT")
    fi
    echo "== [$((++N))] $RUN_ID ($MODEL_NAME ${CKPT})"
    t0=$(date +%s)
    if python src/guard/evaluate.py "${ARGS[@]}"; then
        echo "-- $RUN_ID ok ($(( $(date +%s) - t0 )) s)"
    else
        echo "!! $RUN_ID FALHOU"; STATUS=1
    fi
done < "$LISTA"
exit "$STATUS"
