# Carregado pelos .sbatch logo no início, depois do bloco inline que acha a raiz:
#
#   for PROJECT_DIR in "${PROJECT_DIR:-}" "${SLURM_SUBMIT_DIR:-}" \
#       "$(dirname "$(scontrol show job "${SLURM_JOB_ID:-x}" 2>/dev/null | sed -n 's/^ *Command=\([^ ]*\).*/\1/p')")/.."; do
#       [[ -f "$PROJECT_DIR/cluster/_root.sh" ]] && break; done
#   source "$PROJECT_DIR/cluster/_root.sh" || { echo "ERRO: raiz do projeto não encontrada; use cluster/submit.sh" >&2; exit 2; }
#
# Por que existe (achado A22): o Slurm executa uma CÓPIA do .sbatch em /var/spool (então $0 não aponta
# para o projeto) e resolve --output/--error relativos à pasta de onde o `sbatch` foi chamado.
# Submeter de ~ mandava os logs para ~/log/ (ou os perdia) e rodava o job fora do projeto.
# A raiz é tentada nesta ordem: PROJECT_DIR exportado (cluster/submit.sh), SLURM_SUBMIT_DIR, e o
# caminho original do script (campo Command= do `scontrol show job`).

PROJECT_DIR=$(cd "$PROJECT_DIR" && pwd)
export PROJECT_DIR
cd "$PROJECT_DIR"

# Caminhos REAIS de stdout/stderr deste job (campos StdOut/StdErr do scontrol). Servem para copiar o
# log para a pasta da execução mesmo que o Slurm o tenha gravado fora de log/.
job_log_paths() {
    local info
    info=$(scontrol show job "${SLURM_JOB_ID:-x}" 2>/dev/null || true)
    JOB_STDOUT=$(sed -n 's/^ *StdOut=\(.*\)$/\1/p' <<<"$info" | head -1)
    JOB_STDERR=$(sed -n 's/^ *StdErr=\(.*\)$/\1/p' <<<"$info" | head -1)
    JOB_STDOUT=${JOB_STDOUT:-$PROJECT_DIR/log/slurm-${SLURM_JOB_ID:-x}.out}
    JOB_STDERR=${JOB_STDERR:-$PROJECT_DIR/log/slurm-${SLURM_JOB_ID:-x}.err}
}

# copy_job_logs DESTINO [PREFIXO]: copia stdout/stderr do job para DESTINO/<PREFIXO>.out|.err
copy_job_logs() {
    local dest=$1 prefix=${2:-slurm}
    job_log_paths
    mkdir -p "$dest"
    cp "$JOB_STDOUT" "$dest/$prefix.out" 2>/dev/null || true
    cp "$JOB_STDERR" "$dest/$prefix.err" 2>/dev/null || true
}

job_log_paths
case "$JOB_STDOUT" in
    "$PROJECT_DIR"/log/*) ;;
    *) echo "AVISO: o log deste job está em $JOB_STDOUT (fora de $PROJECT_DIR/log). Submeta com cluster/submit.sh." >&2 ;;
esac
