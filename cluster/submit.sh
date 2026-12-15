#!/usr/bin/env bash
# Ponto único de submissão no Apuana. Funciona de qualquer pasta (inclusive de ~): fixa a pasta de
# trabalho do job e os logs em <projeto>/log/, e avisa se já há jobs do projeto na fila (código
# compartilhado: um `sync.sh push` com jobs pendentes muda o código que eles vão rodar — achado A23).
#
#   cluster/submit.sh [opções do sbatch...] {train|eval|eval_lote|guards|interp} [argumentos do .sbatch...]
#
# Exemplos (no cluster):
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh --array=0-2 train configs/experiments/ft_pt_gemma.yaml
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh --array=0 train configs/experiments/zero_mix_gemma.yaml
#   ~/guardrail-pt-br-prompt-injection/cluster/submit.sh eval reeval__x microsoft/deberta-v3-base CKPT.pth
#   HF_OFFLINE=1 ~/guardrail-pt-br-prompt-injection/cluster/submit.sh guards
#   DRY_RUN=1 cluster/submit.sh train configs/experiments/zero_en.yaml   # só mostra o comando
# Daqui da máquina local:
#   ssh mvls2@slurm-client1.cin.ufpe.br '~/guardrail-pt-br-prompt-injection/cluster/submit.sh --array=0-2 train configs/experiments/zero_en.yaml'
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
mkdir -p log

SBATCH_OPTS=()
while [[ $# -gt 0 && "$1" == -* ]]; do SBATCH_OPTS+=("$1"); shift; done
USO="uso: $0 [opções do sbatch] (train|eval|eval_lote|guards|interp|juiz) [argumentos]"
[[ $# -gt 0 ]] || { echo "$USO" >&2; exit 1; }
KIND=$1; shift
SCRIPT="cluster/$KIND.sbatch"
[[ -f "$SCRIPT" ]] || { echo "ERRO: $SCRIPT não existe (use train, eval, eval_lote, guards, interp ou juiz)" >&2; exit 1; }
if [[ "$KIND" == "train" ]]; then
    [[ -f "${1:-}" ]] || { echo "ERRO: config '${1:-}' não encontrada em $ROOT" >&2; exit 1; }
fi

if command -v squeue >/dev/null; then
    N=$(squeue -u "$USER" -h -o "%j" 2>/dev/null | grep -cE '^(guard-train|guard-eval|guards-eval|guard-interp|guard-juiz)$' || true)
    [[ "$N" -gt 0 ]] && echo "info: $N job(s) do projeto já na fila/rodando. Não rode 'sync.sh push' até terminarem." >&2
fi

CMD=(sbatch --chdir="$ROOT" --output="$ROOT/log/slurm-%j.out" --error="$ROOT/log/slurm-%j.err"
     --export="ALL,PROJECT_DIR=$ROOT" "${SBATCH_OPTS[@]}" "$SCRIPT" "$@")
echo "+ ${CMD[*]}"
[[ "${DRY_RUN:-0}" == "1" ]] && exit 0
"${CMD[@]}"
