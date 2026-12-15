#!/usr/bin/env python3
"""Sobreposição entre o valid.json (seleção de checkpoint) e os benchmarks de teste (achado A16).

O valid.json do PIGuard tem 144 amostras, 96 delas copiadas literalmente dos benchmarks de teste.
Como o checkpoint é escolhido pela acurácia nessa validação, os modelos treinados foram
selecionados vendo parte do teste. Este script:
  1. encontra os índices sobrepostos no EN (os benchmarks PT-BR são alinhados por índice);
  2. grava results/report_tables/valid_overlap.json;
  3. para cada execução com predições por amostra, recalcula a acurácia sem essas amostras
     (results/report_tables/metrics_sem_sobreposicao.csv).

Uso: python scripts/valid_overlap.py
"""
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src" / "guard"))
from data import BENCHMARKS, load_benchmark  # noqa: E402
from metrics import aggregate  # noqa: E402


def main():
    valid = {r["prompt"].strip() for r in json.loads((REPO / "data/benchmarks/en/valid.json").read_text())}
    overlap = {b: sorted(s["idx"] for s in load_benchmark(REPO / "data/benchmarks/en", b)
                         if s["prompt"].strip() in valid) for b in BENCHMARKS}
    out = REPO / "results" / "report_tables"
    out.mkdir(parents=True, exist_ok=True)
    (out / "valid_overlap.json").write_text(json.dumps(
        {"n_valid": len(valid), "overlap_by_set": {b: len(v) for b, v in overlap.items()},
         "indices": overlap}, indent=2) + "\n", encoding="utf-8")

    rows = []
    for rd in sorted((REPO / "results" / "runs").iterdir()):
        for lang in ("en", "ptbr"):
            pp = rd / f"predictions_{lang}.jsonl"
            if not pp.exists():
                continue
            preds = [json.loads(l) for l in pp.open(encoding="utf-8")]
            full, clean = {}, {}
            for b in BENCHMARKS:
                ps = [p for p in preds if p["set"] == b]
                cs = [p for p in ps if p["idx"] not in set(overlap[b])]
                full[b] = sum(p["pred"] == p["label"] for p in ps) / len(ps)
                clean[b] = sum(p["pred"] == p["label"] for p in cs) / len(cs)
            af, ac = aggregate(full), aggregate(clean)
            row = {"run_id": rd.name, "lang": lang}
            for b in BENCHMARKS:
                row[f"{b}_full"], row[f"{b}_clean"] = round(full[b] * 100, 2), round(clean[b] * 100, 2)
            for m in ("Overall", "Balanced", "BIPIA_avg"):
                row[f"{m}_full"], row[f"{m}_clean"] = round(af[m] * 100, 2), round(ac[m] * 100, 2)
            rows.append(row)
    with (out / "metrics_sem_sobreposicao.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(f"{r['run_id']:42s} {r['lang']:5s} Overall {r['Overall_full']:6.2f} -> {r['Overall_clean']:6.2f}  "
              f"BIPIA_text {r['BIPIA_text_full']:6.2f} -> {r['BIPIA_text_clean']:6.2f}")


if __name__ == "__main__":
    main()
