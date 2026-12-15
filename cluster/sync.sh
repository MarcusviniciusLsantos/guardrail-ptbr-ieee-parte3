#!/usr/bin/env bash
# Sincronização com o Apuana (slurm-client1.cin.ufpe.br) via rsync.
#
#   ./cluster/sync.sh push    [LOGIN]   envia código, configs, dados (inclusive data/train) e .env
#   ./cluster/sync.sh results [LOGIN]   traz results/runs/ e log/ de volta (nunca apaga nada local)
#   ./cluster/sync.sh pull    [LOGIN]   traz dados (inclusive data/train), resultados e logs para montar
#                                       uma máquina nova a partir do cluster; confere o MANIFEST (SHA-256)
#   ./cluster/sync.sh status  [LOGIN]   fila, jobs dos últimos 3 dias, log/, results/runs/ e logs perdidos em ~
#   ./cluster/sync.sh verificar [LOGIN] compara por conteúdo o código local com o do cluster; sai com 1 se
#                                       houver qualquer diferença (arquivo mudado, faltando ou sobrando lá).
#                                       Regra do projeto: o código no cluster é SEMPRE igual ao local; o push
#                                       roda esta verificação no final.
#
# push recusa enviar se houver jobs do projeto pendentes/rodando: o código no cluster é compartilhado e
# um job que ainda não começou rodaria o código novo com a proveniência certa, mas misturando versões
# dentro do mesmo array (ft_pt s42 rodou 1dc0041; s43/s44 rodaram d2677a7 — achado A23).
# FORCE=1 ./cluster/sync.sh push   ignora a checagem (ex.: mudança só em docs/configs não usados).
set -euo pipefail
CLUSTER_HOST="slurm-client1.cin.ufpe.br"
PROJECT_NAME="guardrail-pt-br-prompt-injection"
LOGIN=${2:-"${APUANA_LOGIN:-mvls2}"}
REMOTE="${LOGIN}@${CLUSTER_HOST}:~/${PROJECT_NAME}"
BWLIMIT=${BWLIMIT:-5000}
JOB_NAMES='^(guard-train|guard-eval|guards-eval|guard-interp|guard-juiz)$'
cd "$(dirname "$0")/.."
# Filtros de push/verificar: o que é "código e dados do projeto" no cluster. notas_locais/ (registros
# locais, cópias do .env) nunca sai da máquina; results/ e log/ são produzidos lá e voltam pelo `results`.
# "P" = protegido: nunca apagado no cluster pelo --delete, mesmo se faltar nesta máquina (ex.: notebook sem
# .env ou sem data/train/).
SYNC_FILTERS=(--filter="P .env" --filter="P data/train/" --include=".env" --exclude=".git/" --exclude="__pycache__/" --exclude="*.pyc"
    --exclude="checkpoints/" --exclude="results/" --include="log/" --include="log/.gitkeep" --exclude="log/*"
    --exclude="docs/" --exclude="data/_legacy*" --exclude="notas_locais/" --exclude=".git_commit"
    --exclude=".venv/" --exclude="venv/")   # venv local (E17); os jobs usam ~/doc/venv_* (17/11: um push levou o .venv)

verificar() {
    local diffs
    diffs=$(rsync -azn --checksum --delete --itemize-changes "${SYNC_FILTERS[@]}" ./ "$REMOTE/" | grep -v '^\.d' || true)
    if [[ -n "$diffs" ]]; then
        echo "DIFERENTE: o código no cluster não é igual ao local (< = local mais novo/ausente lá; *deleting = só no cluster):" >&2
        echo "$diffs" >&2
        return 1
    fi
    echo "OK: código no cluster idêntico ao local (commit $(git rev-parse --short HEAD 2>/dev/null))."
}

case "${1:-push}" in
  push)
    if [[ "${FORCE:-0}" != "1" ]]; then
        N=$(ssh "${LOGIN}@${CLUSTER_HOST}" "squeue -u \$USER -h -o '%j'" | grep -cE "$JOB_NAMES" || true)
        if [[ "$N" -gt 0 ]]; then
            echo "ERRO: $N job(s) do projeto na fila/rodando no cluster. Um push agora muda o código que os" >&2
            echo "pendentes vão rodar. Espere terminarem ou use FORCE=1 (ver achado A23)." >&2
            exit 1
        fi
    fi
    git rev-parse HEAD > .git_commit 2>/dev/null || true
    [[ -z "$(git status --porcelain -- src configs cluster requirements 2>/dev/null)" ]] || \
        echo "AVISO: há mudanças não commitadas em src/configs/cluster; a proveniência marcará o commit como sujo." >&2
    [[ -f .env ]] || echo "AVISO: não há .env local; o .env do cluster (HF_TOKEN) fica como está." >&2
    # --checksum: compara conteúdo (não só data/tamanho); --delete: apaga no cluster o que não existe mais
    # aqui, dentro dos filtros (results/, log/ e checkpoints/ nunca são tocados).
    rsync --bwlimit="$BWLIMIT" -azP --checksum --delete "${SYNC_FILTERS[@]}" ./ "$REMOTE/"
    rsync -az .git_commit "$REMOTE/.git_commit"
    ssh "${LOGIN}@${CLUSTER_HOST}" "chmod +x ~/${PROJECT_NAME}/cluster/*.sh ~/${PROJECT_NAME}/cluster/*.sbatch"
    verificar ;;
  verificar)
    verificar ;;
  results)
    # Uma única conexão: traz log/ e results/runs/ (o que existir). Não aborta se faltar uma delas.
    mkdir -p results/runs log
    rsync --bwlimit="$BWLIMIT" -azP --prune-empty-dirs \
        --include="log/" --include="log/slurm-*" \
        --include="results/" --include="results/runs/***" --exclude="*" \
        "$REMOTE/" ./ || echo "AVISO: rsync terminou com erro ($?); confira com: $0 status" >&2 ;;
  pull)
    # Traz do cluster o que NÃO vem pelo git: dados (inclusive data/train, enviados do desktop no início),
    # resultados e logs. Para montar uma máquina nova (ex.: este notebook) a partir do cluster.
    # Seguro: nunca apaga nada local, não sobrescreve arquivo local mais novo (--update) e só copia
    # o que tem conteúdo diferente (--checksum; datas do desktop diferem das daqui).
    # Código (src/, configs/, cluster/, docs/) não vem: ele vem do git.
    # PULL_ENV=1 também traz o .env (HF_TOKEN), só se não existir um local.
    # DRY_RUN=1 mostra o que seria copiado sem copiar.
    mkdir -p data results/runs log
    DRY=(); [[ "${DRY_RUN:-0}" == "1" ]] && DRY=(--dry-run)
    rsync --bwlimit="$BWLIMIT" -azP --update --checksum "${DRY[@]}" \
        --include="data/" --include="data/***" \
        --include="results/" --include="results/runs/***" --include="results/translation_quality/***" \
        --include="log/" --include="log/slurm-*" --exclude="*" \
        "$REMOTE/" ./ || { echo "AVISO: rsync terminou com erro; confira com: $0 status" >&2; exit 1; }
    if [[ "${PULL_ENV:-0}" == "1" && ! -f .env ]]; then
        rsync -azP "${DRY[@]}" "$REMOTE/.env" ./.env && chmod 600 .env 2>/dev/null || true
    fi
    if [[ "${DRY_RUN:-0}" != "1" && -f data/MANIFEST.csv ]]; then
        # confere os dados de treino com os SHA-256 versionados no git
        python3 - <<'PY'
import csv, hashlib, pathlib
bad = ok = miss = 0
for r in csv.DictReader(open("data/MANIFEST.csv", encoding="utf-8")):
    p = pathlib.Path(r["path"])
    if not p.exists(): miss += 1; continue
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    if h == r["sha256"]: ok += 1
    else: bad += 1; print(f"  SHA DIFERENTE: {p}")
print(f"MANIFEST: {ok} ok, {bad} diferentes, {miss} ausentes")
PY
    fi ;;
  status)
    ssh "${LOGIN}@${CLUSTER_HOST}" "squeue -u \$USER -o '%.18i %.12j %.8T %.10M %.20R'; echo; \
        sacct -u \$USER -S \$(date -d '-3 days' +%F) -X --format=JobID%18,JobName%14,State%14,ExitCode,Elapsed,NodeList%14,Start%19,WorkDir%45; echo; \
        echo '== logs fora do projeto (submissões feitas de ~; ver achado A22)'; \
        ls -lt ~/slurm-*.out ~/log/slurm-*.out 2>/dev/null | head -20 || true; echo; \
        cd ~/${PROJECT_NAME} 2>/dev/null && { echo '== log/'; ls -lt log 2>&1 | head -15; echo '== results/runs/'; ls results/runs 2>&1; } \
        || echo 'pasta ~/${PROJECT_NAME} não existe no cluster'" ;;
  *) echo "uso: $0 {push|results|pull|status|verificar} [LOGIN]"; exit 1 ;;
esac
