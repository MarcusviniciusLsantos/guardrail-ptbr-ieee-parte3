#!/usr/bin/env python3
"""Regenera results/interp/LARGE_FILES.md: SHA-256, tamanho e receita de cada arquivo de results/interp/_grande/
(fora do git). Rodar depois de trazer saídas novas do Apuana. Uso: python3 scripts/interp/large_files.py"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
G = REPO / "results" / "interp" / "_grande"
REC = [
    (r"^e28/", "E28: `INTERP_SCRIPT=src/interp/e28_ig.py cluster/submit.sh --exclude=cluster-node3 interp` (job 34060)"),
    (r"^e19/", "E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822)"),
    (r"^sintaxe_", "E17 fase 6 (local, CPU): cache do Stanza criado por `scripts/interp/fase6_sintaxe.py`"),
    (r"^hidden_es__|^meta_es__", "E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202)"),
    (r"^sanidade_cascata__", "E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082)"),
    (r"^(mapa2b|meta2b)__", "E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp`"),
    (r"^alinhamento", "E17: `cluster/submit.sh interp --alinhar`"),
    (r"^(hidden|meta|ig|sanidade)__", "E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998)"),
    (r"^logs/", "cópias dos logs Slurm dos jobs acima"),
]


def tam(b):
    for u in "BKMG":
        if b < 1024:
            return f"{b:.0f}{u}" if u in "BK" else f"{b:.1f}{u}"
        b /= 1024
    return f"{b:.1f}T"


def main():
    rows, tot = [], 0
    for p in sorted(G.rglob("*")):
        if not p.is_file():
            continue
        n = str(p.relative_to(G))
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        tot += p.stat().st_size
        rec = next((r for pat, r in REC if re.search(pat, n)), "—")
        rows.append(f"| `{n}` | {tam(p.stat().st_size)} | `{h}` | {rec} |")
    txt = f"""# Arquivos grandes da linha interp-ptbr (fora do git)

`results/interp/_grande/` está no `.gitignore` ({len(rows)} arquivos, {tam(tot)}). A cópia de referência fica no
Apuana, em `~/guardrail-pt-br-prompt-injection/results/interp/_grande/` (exceto os caches `sintaxe_*`, criados
localmente). Para trazer e conferir:

```
rsync -az apuana:~/guardrail-pt-br-prompt-injection/results/interp/_grande/ results/interp/_grande/
sha256sum -c <(sed -n 's/^| `\\([^`]*\\)` | [^|]* | `\\([0-9a-f]*\\)`.*/\\2  results\\/interp\\/_grande\\/\\1/p' results/interp/LARGE_FILES.md)
```

Só é preciso para refazer as análises locais (`scripts/interp/*.py`); os CSVs, figuras e blocos GERADO que elas
produzem já estão no git. Formatos: docstrings de `src/interp/extrair.py` e `src/interp/deberta_base.py`.
Gerado por `scripts/interp/large_files.py`.

| arquivo | tamanho | SHA-256 | como recriar |
|---|---|---|---|
""" + "\n".join(rows) + "\n"
    (REPO / "results" / "interp" / "LARGE_FILES.md").write_text(txt, encoding="utf-8")
    print(len(rows), tam(tot))


if __name__ == "__main__":
    main()
