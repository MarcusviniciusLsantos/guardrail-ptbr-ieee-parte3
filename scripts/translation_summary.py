#!/usr/bin/env python3
"""Resume as métricas de qualidade de tradução (X-COMET-QE, BLASER-QE, SONAR, chrF) por conjunto.

Entrada: JSONL por amostra gerados por src/translation_quality/translation_validation.py
(no histórico: prompt-injection-experiments/analysis_outputs/translation_validation_gemma-4-31B-merged).
Saída: results/translation_quality/summary_by_set.csv (+ cópia dos JSONL por amostra, gz para o treino).
"""
import argparse, csv, gzip, json, shutil, statistics as st
from pathlib import Path

ORDER = ["train", "valid", "wildguard", "BIPIA_text", "BIPIA_code", "NotInject_one", "NotInject_two", "NotInject_three"]
LABEL = {"train": "train", "valid": "valid", "wildguard": "WildGuard", "BIPIA_text": "BIPIA text",
         "BIPIA_code": "BIPIA code", "NotInject_one": "NotInject 1", "NotInject_two": "NotInject 2",
         "NotInject_three": "NotInject 3"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("../prompt-injection-experiments/analysis_outputs/"
                                                     "translation_validation_gemma-4-31B-merged"))
    ap.add_argument("--out", type=Path, default=Path("results/translation_quality"))
    a = ap.parse_args()
    rows = []
    for name in ORDER:
        p = a.src / f"{name}.jsonl"
        recs = [json.loads(l) for l in p.open(encoding="utf-8")]
        def col(k): return [r[k] for r in recs if r.get(k) is not None]
        x, b, s, c = col("xcomet_qe"), col("blaser_qe"), col("sonar_cosine"), col("chrf")
        spans = [r.get("xcomet_error_spans") or [] for r in recs]
        rows.append({"set": name, "conjunto": LABEL[name], "n": len(recs),
                     "xcomet": round(st.mean(x), 4), "xcomet_p10": round(st.quantiles(x, n=10)[0], 4),
                     "blaser": round(st.mean(b), 4), "sonar": round(st.mean(s), 4),
                     "sonar_lt_0_80": round(sum(v < 0.8 for v in s) / len(s), 4),
                     "chrf": round(st.mean(c), 2) if c else "",
                     "share_major_or_critical": round(sum(any(e.get("severity") in ("major", "critical") for e in sp)
                                                          for sp in spans) / len(recs), 4)})
        dst = a.out / "per_sample" / (f"{name}.jsonl.gz" if name == "train" else f"{name}.jsonl")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if name == "train":
            with p.open("rb") as fi, gzip.open(dst, "wb", compresslevel=9) as fo:
                shutil.copyfileobj(fi, fo)
        else:
            shutil.copy2(p, dst)
    with (a.out / "summary_by_set.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
