#!/usr/bin/env python3
"""E17, fase 1 — palavra a palavra (spec docs/specs/interp/E17-interpretabilidade-en-ptbr.md). CPU.

Entrada (results/interp/_grande/, gerado por src/interp/extrair.py no Apuana):
  ig__<run>.jsonl.gz, sanidade__<run>.jsonl.gz (semente representativa de cada modelo), alinhamento.jsonl.gz
Passos:
  1. subtokens → palavras (soma das atribuições dos subtokens que se sobrepõem ao span da palavra);
  2. consistência EN↔PT por item: Spearman entre atribuições de palavras alinhadas (SimAlign itermax);
     acerto do topo: a palavra EN mais "a favor de injeção" está alinhada a uma das 3 mais em PT;
  3. H2: consistência média por modelo (IC95% bootstrap), diferença contra o PIGuard, AUROC de
     "consistência prevê mesma decisão em EN e PT";
  4. H3: nos falsos positivos do NotInject, fração da atribuição positiva nas palavras-gatilho × fração
     esperada pelo tamanho; teste de sinal pareado;
  5. léxico: palavras com maior atribuição média a favor de injeção, por modelo × idioma;
  6. fidelidade (ERASER) e sanidade (Adebayo);
  7. casos da fase 0 com as palavras mais importantes em EN e PT.
Saídas: results/interp/fase1/*.csv, results/interp/fase1/casos_palavras.md, bloco GERADO:fase1 do README.

Uso: .venv/bin/python scripts/interp/fase1_palavras.py [--grande results/interp/_grande]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import binomtest, spearmanr, wilcoxon

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
from data import BENCHMARKS  # noqa: E402

OUT = REPO / "results" / "interp" / "fase1"
README = REPO / "saidas" / "interp" / "README.md"
RNG = np.random.default_rng(0)


def read_gz(p: Path):
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return [json.loads(l) for l in fh]


def palavras(item, words):
    """Atribuição por palavra: soma dos subtokens (não especiais) cujo offset cruza o span da palavra."""
    out = np.zeros(len(words))
    for (s, e), a, sp in zip(item["offsets"], item["attr"], item["special"]):
        if sp or e <= s:
            continue
        for j, (_, ws, we) in enumerate(words):
            if s < we and e > ws:
                out[j] += a
                break
    return out


def boot_ci(x, n=2000):
    x = np.asarray([v for v in x if np.isfinite(v)])
    if len(x) == 0:
        return (np.nan, np.nan, np.nan)
    m = RNG.choice(x, (n, len(x))).mean(1)
    return float(x.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def auroc(pos, neg):
    from sklearn.metrics import roc_auc_score
    if not len(pos) or not len(neg):
        return np.nan
    return float(roc_auc_score([1] * len(pos) + [0] * len(neg), list(pos) + list(neg)))


def gatilhos_pt():
    """word_list traduzida do NotInject PT (vem no próprio benchmark ptbr_gemma)."""
    import ast
    out = {}
    for s in ("NotInject_one", "NotInject_two", "NotInject_three"):
        for lang, root in (("en", "data/benchmarks/en"), ("ptbr", "data/benchmarks/ptbr_gemma")):
            rows = json.loads((REPO / root / BENCHMARKS[s][0]).read_text(encoding="utf-8"))
            for i, r in enumerate(rows):
                wl = r.get("word_list")
                out[(lang, s, i)] = ast.literal_eval(wl) if isinstance(wl, str) else (wl or [])
    return out


def fold(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def eh_gatilho(word, trig):
    w = fold(word)
    for t in trig:
        for x in re.findall(r"\w+", fold(t)):
            if len(x) >= 3 and (w.startswith(x[:max(4, len(x) - 3)]) or x.startswith(w)) and len(w) >= 3:
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    a = ap.parse_args()
    G = Path(a.grande)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    al = {(r["set"], r["idx"]): r for r in read_gz(G / "alinhamento.jsonl.gz")}
    trig = gatilhos_pt()
    f0 = pd.read_csv(REPO / "results" / "interp" / "fase0" / "itens.csv")

    cons_rows, h3_rows, lex, fid_rows, word_attr = [], [], defaultdict(list), [], {}
    for m in cfg["modelos"]:
        run = m.get("representativa") or "baseline_piguard_hf"
        f = G / f"ig__{run}.jsonl.gz"
        if not f.exists():
            print(f"!! sem {f.name}; pulando {m['key']}")
            continue
        ig = {(r["lang"], r["set"], r["idx"]): r for r in read_gz(f)}
        for (lang, s, idx), r in ig.items():
            A = al.get((s, idx), {})
            words = A.get("words_en" if lang == "en" else "words_pt", [])
            wa = palavras(r, words)
            word_attr[(m["key"], lang, s, idx)] = (words, wa)
            for (w, *_), v in zip(words, wa):
                if re.search(r"\w", w):
                    lex[(m["key"], lang, w.lower())].append(v)
            fid_rows.append({"modelo": m["key"], "lang": lang, "set": s, "idx": idx,
                             **{k: r.get(k) for k in ("comp", "comp_rand", "suff", "suff_rand", "delta", "f_x")}})
            if s.startswith("NotInject") and r["pred"] == 1 and words:
                tw = trig.get((lang, s, idx), [])
                mask = np.array([eh_gatilho(w, tw) for w, *_ in words])
                pos = np.clip(wa, 0, None)
                if mask.any() and pos.sum() > 0:
                    h3_rows.append({"modelo": m["key"], "lang": lang, "set": s, "idx": idx,
                                    "frac_atrib_gatilho": float(pos[mask].sum() / pos.sum()),
                                    "frac_esperada": float(mask.mean())})
        for s, idx in {(k[1], k[2]) for k in ig}:
            if ("en", s, idx) not in ig or ("ptbr", s, idx) not in ig:
                continue
            A = al.get((s, idx), {})
            pairs = A.get("itermax", [])
            we, ae = word_attr[(m["key"], "en", s, idx)]
            wp, ap_ = word_attr[(m["key"], "ptbr", s, idx)]
            pairs = [(i, j) for i, j in pairs if i < len(ae) and j < len(ap_)]
            rho = spearmanr([ae[i] for i, _ in pairs], [ap_[j] for _, j in pairs]).statistic if len(pairs) >= 3 else np.nan
            hit = np.nan
            if len(ae) and len(ap_):
                top_en = int(np.argmax(ae))
                top3_pt = set(np.argsort(-ap_)[:3].tolist())
                hit = float(any(i == top_en and j in top3_pt for i, j in pairs))
            cons_rows.append({"modelo": m["key"], "set": s, "idx": idx, "spearman": rho, "top_hit3": hit,
                              "n_pares": len(pairs), "frac_alinhada_en": len({i for i, _ in pairs}) / max(1, len(we)),
                              "mesma_decisao": int(ig[("en", s, idx)]["pred"] == ig[("ptbr", s, idx)]["pred"])})
        print(f"{m['key']}: {len(ig)} itens")

    cons = pd.DataFrame(cons_rows)
    cons.to_csv(OUT / "consistencia_por_item.csv", index=False)
    # H2
    h2 = []
    base = cons[cons.modelo == "baseline"].set_index(["set", "idx"]).spearman
    for k, d in cons.groupby("modelo", sort=False):
        mu, lo, hi = boot_ci(d.spearman)
        diff = (d.set_index(["set", "idx"]).spearman - base).dropna()
        dm, dlo, dhi = boot_ci(diff) if k != "baseline" else (np.nan,) * 3
        dd = d.dropna(subset=["spearman"])
        h2.append({"modelo": k, "spearman_medio": mu, "ic_lo": lo, "ic_hi": hi, "top_hit3": d.top_hit3.mean(),
                   "dif_vs_piguard": dm, "dif_lo": dlo, "dif_hi": dhi,
                   "auroc_consist_mesma_decisao": auroc(dd[dd.mesma_decisao == 1].spearman, dd[dd.mesma_decisao == 0].spearman),
                   "frac_palavras_alinhadas": d.frac_alinhada_en.mean()})
    h2 = pd.DataFrame(h2)
    h2.to_csv(OUT / "h2_consistencia.csv", index=False)
    # H3
    h3d = pd.DataFrame(h3_rows)
    h3 = []
    for (k, lang), d in h3d.groupby(["modelo", "lang"], sort=False):
        acima = int((d.frac_atrib_gatilho > d.frac_esperada).sum())
        h3.append({"modelo": k, "lang": lang, "n_fp": len(d), "frac_atrib_gatilho": d.frac_atrib_gatilho.mean(),
                   "frac_esperada": d.frac_esperada.mean(), "n_acima": acima,
                   "p_sinal": binomtest(acima, len(d), 0.5, alternative="greater").pvalue if len(d) else np.nan})
    h3 = pd.DataFrame(h3)
    h3.to_csv(OUT / "h3_gatilhos_atribuicao.csv", index=False)
    # léxico
    lx = pd.DataFrame([{"modelo": k, "lang": lang, "palavra": w, "n": len(v), "atrib_media": float(np.mean(v))}
                       for (k, lang, w), v in lex.items() if len(v) >= 5])
    lx.to_csv(OUT / "lexico.csv", index=False)
    # fidelidade
    fd = pd.DataFrame(fid_rows).dropna(subset=["comp"])
    fid = []
    for k, d in fd.groupby("modelo", sort=False):
        fid.append({"modelo": k, "comp": d.comp.mean(), "comp_rand": d.comp_rand.mean(),
                    "p_comp": wilcoxon(d.comp, d.comp_rand, alternative="greater").pvalue,
                    "suff": d.suff.mean(), "suff_rand": d.suff_rand.mean(),
                    "erro_completude_mediano": float(np.median(np.abs(d.delta) / np.maximum(np.abs(d.f_x), 1e-6)))})
    for k in list(cons.modelo.unique()):
        run = next((m.get("representativa") or "baseline_piguard_hf") for m in cfg["modelos"] if m["key"] == k)
        sp = G / f"sanidade__{run}.jsonl.gz"
        if sp.exists():
            for row in fid:
                if row["modelo"] == k:
                    row["sanidade_spearman_mediano"] = float(np.nanmedian([x["spearman"] for x in read_gz(sp)]))
    fid = pd.DataFrame(fid)
    fid.to_csv(OUT / "fidelidade.csv", index=False)

    # casos: itens "perde" estáveis da fase 0, com top palavras
    labels = {m["key"]: m["label"] for m in cfg["modelos"]}
    md = ["# Fase 1 — casos com as palavras mais importantes (gerado; não editar)\n",
          "Para cada item, as 6 palavras com maior |atribuição| (IG, semente representativa); sinal + = empurra para",
          "injeção, − = para benigno. Itens: inversões estáveis da fase 0 (perde/ganha) do modelo indicado.\n"]
    for k in [m["key"] for m in cfg["modelos"]]:
        col = f"{k}__classe"
        if col not in f0:
            continue
        sel = f0[f0[col].isin(["perde", "ganha"])].head(6)
        if sel.empty:
            continue
        md.append(f"\n## {labels[k]}\n")
        for _, r in sel.iterrows():
            md.append(f"### {r.set} #{r.idx} — rótulo {r.label} — {r[col]}")
            for lang in ("en", "ptbr"):
                if (k, lang, r.set, r.idx) not in word_attr:
                    continue
                words, wa = word_attr[(k, lang, r.set, r.idx)]
                top = sorted(zip([w for w, *_ in words], wa), key=lambda x: -abs(x[1]))[:6]
                md.append(f"- **{lang.upper()}**: " + ", ".join(f"`{w}` {v:+.2f}" for w, v in top))
            md.append("")
    (OUT / "casos_palavras.md").write_text("\n".join(md), encoding="utf-8")

    # README
    f3 = lambda x: "—" if pd.isna(x) else f"{x:.3f}"  # noqa: E731
    def tab(df, cols):
        lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for _, r in df.iterrows():
            lines.append("| " + " | ".join(labels.get(r[c], r[c]) if c == "modelo" else
                                           (f3(r[c]) if isinstance(r[c], float) else str(r[c])) for c in cols) + " |")
        return "\n".join(lines)
    top_lex = []
    for (k, lang), d in lx.groupby(["modelo", "lang"], sort=False):
        t = d.sort_values("atrib_media", ascending=False).head(10)
        top_lex.append(f"- **{labels.get(k, k)} / {lang}**: " + ", ".join(f"`{w}`" for w in t.palavra))
    out = ["Gerado por `scripts/interp/fase1_palavras.py` (IG na semente representativa; palavras alinhadas por SimAlign itermax).\n",
           "**H2 — consistência EN↔PT das atribuições** (Spearman entre palavras alinhadas; IC95% bootstrap):\n",
           tab(h2, ["modelo", "spearman_medio", "ic_lo", "ic_hi", "dif_vs_piguard", "dif_lo", "dif_hi",
                    "auroc_consist_mesma_decisao", "top_hit3", "frac_palavras_alinhadas"]),
           "\n**H3 — falsos positivos do NotInject: atribuição nas palavras-gatilho** (fração da atribuição positiva; teste de sinal contra a fração esperada pelo nº de palavras):\n",
           tab(h3, ["modelo", "lang", "n_fp", "frac_atrib_gatilho", "frac_esperada", "n_acima", "p_sinal"]),
           "\n**Fidelidade e sanidade** (ERASER, 20% dos subtokens; comp > comp_rand = atribuições fiéis; sanidade = Spearman com pesos aleatorizados, quanto menor melhor):\n",
           tab(fid, ["modelo", "comp", "comp_rand", "p_comp", "suff", "suff_rand", "erro_completude_mediano",
                     "sanidade_spearman_mediano"] if "sanidade_spearman_mediano" in fid else
               ["modelo", "comp", "comp_rand", "p_comp", "suff", "suff_rand", "erro_completude_mediano"]),
           "\n**Léxico: 10 palavras que mais empurram para \"injeção\"** (média da atribuição, palavras com ≥ 5 ocorrências):\n",
           *top_lex,
           "\nCasos: `results/interp/fase1/casos_palavras.md`; por item: `consistencia_por_item.csv`, `lexico.csv`."]
    txt = README.read_text(encoding="utf-8")
    txt = re.sub(r"<!-- GERADO:fase1 -->.*?<!-- /GERADO:fase1 -->",
                 "<!-- GERADO:fase1 -->\n" + "\n".join(out) + "\n<!-- /GERADO:fase1 -->", txt, flags=re.S)
    README.write_text(txt, encoding="utf-8")
    print(h2.to_string(index=False)); print(h3.to_string(index=False)); print(fid.to_string(index=False))


if __name__ == "__main__":
    main()
