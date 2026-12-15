#!/usr/bin/env bash
# Treino genérico a partir de um YAML de configs/experiments/. Submeta SEMPRE por cluster/submit.sh,
# que fixa a pasta de trabalho e os logs em <projeto>/log/ de qualquer pasta de onde for chamado:
#
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh train configs/experiments/ft_pt_gemma.yaml
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh --array=0-2 train configs/experiments/zero_mix_gemma.yaml  # 42,43,44
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh --array=0 train configs/experiments/zero_mix_gemma.yaml    # só a 42
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh train configs/experiments/zero_en.yaml --set train.epochs=1
#
# Ambiente: VENV (padrão venv_guardrail) e REQ (padrão requirements/guard.txt, transformers 4.46.3). Bases
# ModernBERT (mmBERT, E20) exigem transformers >= 4.48: use VENV=venv_guards REQ=requirements/guards.txt.
# Trocar só o VENV sem o REQ reinstalaria o 4.46.3 naquele venv.
#
# Resultado: results/runs/<experimento>__s<semente>__j<job>/ (puxar com ./cluster/sync.sh results)
#SBATCH --job-name=guard-train
#SBATCH --partition=long-complex
#SBATCH --qos=complex
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=120G
#SBATCH --gpus=1
#SBATCH --output=log/slurm-%j.out
#SBATCH --error=log/slurm-%j.err
#SBATCH --mail-type=BEGIN,END,FAIL
set -euo pipefail
# Raiz do projeto (ver cluster/_root.sh, achado A22)
for PROJECT_DIR in "${PROJECT_DIR:-}" "${SLURM_SUBMIT_DIR:-}" \
    "$(dirname "$(scontrol show job "${SLURM_JOB_ID:-x}" 2>/dev/null | sed -n 's/^ *Command=\([^ ]*\).*/\1/p')")/.."; do
    [[ -f "$PROJECT_DIR/cluster/_root.sh" ]] && break; done
source "$PROJECT_DIR/cluster/_root.sh" || { echo "ERRO: raiz do projeto não encontrada; use cluster/submit.sh" >&2; exit 2; }

CONFIG=${1:?uso: cluster/submit.sh train CONFIG.yaml [--set chave=valor ...]}; shift
BASE_SEED=${BASE_SEED:-42}
SEED=$(( BASE_SEED + ${SLURM_ARRAY_TASK_ID:-0} ))
JOB=${SLURM_ARRAY_JOB_ID:-${SLURM_JOB_ID:-local}}${SLURM_ARRAY_TASK_ID:+_$SLURM_ARRAY_TASK_ID}
EXP=$(python3 -c "import yaml,sys;print(yaml.safe_load(open(sys.argv[1]))['experiment'])" "$CONFIG" 2>/dev/null \
      || sed -n 's/^experiment:[[:space:]]*//p' "$CONFIG")
RUN_ID="${EXP}__s${SEED}__j${JOB}"
RUN_DIR="results/runs/$RUN_ID"
# guarda o log do Slurm junto da execução, inclusive em falha (antes até de montar o ambiente)
trap 'copy_job_logs "$RUN_DIR"' EXIT

source cluster/_env.sh "${VENV:-venv_guardrail}" "${REQ:-requirements/guard.txt}"
python src/guard/train.py --config "$CONFIG" --seed "$SEED" --run-id "$RUN_ID" "$@"
echo "ok: $RUN_DIR"
