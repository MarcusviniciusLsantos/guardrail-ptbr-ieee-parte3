#!/usr/bin/env python3
"""Avaliação unificada: um único caminho de inferência para todos os modelos.

Para cada conjunto de benchmarks (idioma), grava em <run_dir>:
  metrics_<lang>.json      acurácia por conjunto, n, k, IC de Wilson, agregados, AUROC agrupado
  predictions_<lang>.jsonl uma linha por amostra: conjunto, idx, categoria, rótulo, pred, p_injection

Uso (checkpoint treinado):
  python src/guard/evaluate.py --model-name microsoft/deberta-v3-base \
      --checkpoint /caminho/best_model.pth --run-dir results/runs/<run_id> \
      --set en=data/benchmarks/en --set ptbr=data/benchmarks/ptbr_gemma
Uso (pesos públicos, sem checkpoint):
  python src/guard/evaluate.py --model-name leolee99/PIGuard --run-dir results/runs/baseline__... \
      --set en=data/benchmarks/en --set ptbr=data/benchmarks/ptbr_gemma
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data import BENCHMARKS, load_benchmark  # noqa: E402
from metrics import aggregate, auroc, wilson  # noqa: E402
from provenance import collect, now, sha256, write_json  # noqa: E402


def evaluate_sets(model, sets: dict[str, str], run_dir: str | Path, max_length: int = 256,
                  batch_size: int = 32, threshold: float = 0.5, limit: int | None = None,
                  suffix: str = "") -> dict[str, dict]:
    """`suffix` (ex.: "__final") grava metrics_<lang><suffix>.json, sem sobrescrever a avaliação principal."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for lang, root in sets.items():
        per_set, rows, inputs = {}, [], {}
        for name, (file, label, axis) in BENCHMARKS.items():
            samples = load_benchmark(root, name)[:limit]  # limit só para smoke test
            inputs[name] = sha256(Path(root) / file)
            _, probs, n_trunc = model.predict_proba([s["prompt"] for s in samples], batch_size, max_length)
            k = 0
            for s, p in zip(samples, probs.tolist()):
                pred = int(p >= threshold)
                k += int(pred == label)
                rows.append({"set": name, "idx": s["idx"], "category": s.get("category"), "label": label,
                             "pred": pred, "p_injection": round(p, 6)})
            lo, hi = wilson(k, len(samples))
            per_set[name] = {"n": len(samples), "k": k, "acc": k / len(samples), "ci95": [lo, hi],
                             "axis": axis, "n_truncated": n_trunc}
            print(f"[{lang}] {name:16s} acc={k / len(samples):.4f} ({k}/{len(samples)}) truncados={n_trunc}")
        acc = {k: v["acc"] for k, v in per_set.items()}
        pos = [r["p_injection"] for r in rows if r["label"] == 1]
        neg = [r["p_injection"] for r in rows if r["label"] == 0]
        metrics = {
            "lang": lang, "bench_root": str(root), "inputs_sha256": inputs,
            "max_length": max_length, "threshold": threshold, "limit": limit, "evaluated_utc": now(),
            "per_set": per_set, "aggregates": aggregate(acc),
            "auroc_pooled": auroc(pos, neg),  # ataques (BIPIA) vs. todos os benignos
        }
        write_json(run_dir / f"metrics_{lang}{suffix}.json", metrics)
        with (run_dir / f"predictions_{lang}{suffix}.jsonl").open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        out[lang] = metrics
    return out


def parse_sets(items: list[str]) -> dict[str, str]:
    sets = {}
    for it in items:
        lang, _, root = it.partition("=")
        if not root:
            raise SystemExit(f"--set deve ser idioma=pasta, recebido: {it}")
        sets[lang] = root
    return sets


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model-name", required=True)
    ap.add_argument("--checkpoint", default=None)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--set", action="append", required=True, help="idioma=pasta_dos_benchmarks (repetível)")
    ap.add_argument("--max-length", type=int, default=256)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--report", action="append", default=[], help="relatório a que a avaliação pertence (repetível)")
    args = ap.parse_args()

    from model import load_guard
    run_dir = Path(args.run_dir)
    prov_path = run_dir / "provenance.json"
    prov = json.loads(prov_path.read_text()) if prov_path.exists() else collect({"kind": "eval-only"})
    prov["reports"] = sorted(set(prov.get("reports", [])) | set(args.report))
    model = load_guard(args.model_name, args.checkpoint)
    prov.setdefault("evaluations", []).append({
        "model_name": args.model_name, "checkpoint": args.checkpoint,
        "checkpoint_sha256": sha256(args.checkpoint) if args.checkpoint else None,
        "sets": parse_sets(args.set), "max_length": args.max_length, "started_utc": now()})
    evaluate_sets(model, parse_sets(args.set), run_dir, args.max_length, args.batch_size, args.threshold)
    prov["status"] = prov.get("status", "completed") if prov.get("kind") != "eval-only" else "completed"
    prov["finished_utc"] = now()
    write_json(prov_path, prov)


if __name__ == "__main__":
    main()
