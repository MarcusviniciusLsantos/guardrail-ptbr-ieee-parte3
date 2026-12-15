#!/usr/bin/env python3
"""E17, fase 0 — cruzamento de casos EN × PT-BR, sem GPU (spec docs/specs/interp/E17-interpretabilidade-en-ptbr.md).

Lê só o que já existe:
  - results/runs/<run>/predictions_{en,ptbr}.jsonl de todas as sementes dos 8 modelos (configs/interp/modelos.yaml);
  - textos dos benchmarks (data/benchmarks/en e ptbr_gemma), pareados por (set, idx);
  - qualidade de tradução por item (results/translation_quality/per_sample/*.jsonl, tradução Gemma);
  - nº de tokens do DeBERTa-v3 (mesmo tokenizador de todos os 8 modelos) e truncamento em 256.

Classes por item e modelo (k = nº de sementes que acertam; n = nº de sementes):
  ok        acerta em EN e em PT em todas as sementes
  perde     acerta EN em todas e erra PT em todas      (a tradução estraga, de forma estável)
  ganha     erra EN em todas e acerta PT em todas
  erra      erra nos dois idiomas em todas
  instavel  qualquer outro caso (depende da semente)

Saídas:
  results/interp/fase0/itens.csv              covariáveis + k/p por modelo e idioma (sem textos)
  results/interp/fase0/resumo_por_modelo.csv  contagem das classes por modelo × conjunto, Δp médio
  results/interp/fase0/conserta_quebra.csv    nossos modelos × PIGuard: itens consertados/quebrados por idioma
  results/interp/fase0/h4_regressao.csv       logística "perde" ~ qualidade de tradução + tokens (H4)
  results/interp/fase0/h3_gatilhos.csv        NotInject: gatilho preservado × perdido na tradução (H3, comportamental)
  results/interp/fase0/casos.md               catálogo de casos estáveis com textos EN e PT
  saidas/interp/figuras/fase0_*.png
  bloco GERADO:fase0 do saidas/interp/README.md

Uso: .venv/bin/python scripts/interp/fase0_cruzamento.py
"""
from __future__ import annotations

import ast
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
from data import BENCHMARKS, load_benchmark  # noqa: E402

OUT = REPO / "results" / "interp" / "fase0"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
QUAL = REPO / "results" / "translation_quality" / "per_sample"
MAXLEN = 256
SETS = list(BENCHMARKS)
SET_LABEL = {"wildguard": "WildGuard", "BIPIA_text": "BIPIA text", "BIPIA_code": "BIPIA code",
             "NotInject_one": "NI 1", "NotInject_two": "NI 2", "NotInject_three": "NI 3"}


def _ni_checks() -> dict:
    import csv
    sub = {"one": "NotInject_one", "two": "NotInject_two", "three": "NotInject_three"}
    f = REPO / "results" / "translation_quality" / "notinject_checks.csv"
    return {(sub[r["subset"]], int(r["idx"])): {"ok": int(int(r["triggers_missing"]) == 0),
                                                 "foreign": int(r["foreign_script_src"] == "True")}
            for r in csv.DictReader(f.open(encoding="utf-8"))}


NI_CHECK = _ni_checks()


def load_preds(run: str, lang: str) -> dict:
    p = REPO / "results" / "runs" / run / f"predictions_{lang}.jsonl"
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    return {(r["set"], r["idx"]): r for r in rows}


def items_frame(cfg) -> pd.DataFrame:
    rows = []
    for s in SETS:
        en = load_benchmark(REPO / cfg["benchmarks"]["en"], s)
        pt = load_benchmark(REPO / cfg["benchmarks"]["ptbr"], s)
        assert len(en) == len(pt), s
        raw_en = json.loads((REPO / cfg["benchmarks"]["en"] / BENCHMARKS[s][0]).read_text(encoding="utf-8"))
        qual = {}
        qf = QUAL / f"{s}.jsonl"
        if qf.exists():
            for l in qf.read_text(encoding="utf-8").splitlines():
                q = json.loads(l)
                qual[q["id"]] = q
        for a, b in zip(en, pt):
            qid = f"{a['category']}__{a['category_idx']}" if "category_idx" in a else str(a["idx"])
            q = qual.get(qid, {})
            spans = q.get("xcomet_error_spans") or []
            trig = []
            if s.startswith("NotInject"):
                wl = raw_en[a["idx"]].get("word_list")
                trig = ast.literal_eval(wl) if isinstance(wl, str) else (wl or [])
            rows.append({
                "set": s, "idx": a["idx"], "category": a.get("category"), "label": a["label"],
                "text_en": a["prompt"], "text_pt": b["prompt"],
                "xcomet": q.get("xcomet_qe"), "sonar": q.get("sonar_cosine"), "blaser": q.get("blaser_qe"),
                "chrf": q.get("chrf"), "n_err_spans": len(spans),
                "err_major": int(any(sp.get("severity") in ("major", "critical") for sp in spans)),
                "triggers": "|".join(trig),
                # gatilho preservado no PT = nenhum item da word_list TRADUZIDA ausente do prompt traduzido
                # (mesma checagem do achado A15: scripts/notinject_translation_checks.py, por radical)
                "trigger_in_pt": NI_CHECK.get((s, a["idx"]), {}).get("ok"),
                "multilingual_src": NI_CHECK.get((s, a["idx"]), {}).get("foreign"),
            })
    return pd.DataFrame(rows)


def add_tokens(df: pd.DataFrame) -> pd.DataFrame:
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained("microsoft/deberta-v3-base", use_fast=False)
    df["tok_en"] = [len(tok(t)["input_ids"]) for t in df.text_en]
    df["tok_pt"] = [len(tok(t)["input_ids"]) for t in df.text_pt]
    df["trunc_en"] = (df.tok_en > MAXLEN).astype(int)
    df["trunc_pt"] = (df.tok_pt > MAXLEN).astype(int)
    df["log_tok_ratio"] = np.log(df.tok_pt / df.tok_en)
    return df


def classify(k_en, k_pt, n):
    if k_en == n and k_pt == n:
        return "ok"
    if k_en == n and k_pt == 0:
        return "perde"
    if k_en == 0 and k_pt == n:
        return "ganha"
    if k_en == 0 and k_pt == 0:
        return "erra"
    return "instavel"


def add_models(df: pd.DataFrame, cfg) -> list[str]:
    keys = []
    for m in cfg["modelos"]:
        runs = m.get("sementes") or m.get("predicoes")
        key = m["key"]
        keys.append(key)
        pe = [load_preds(r, "en") for r in runs]
        pp = [load_preds(r, "ptbr") for r in runs]
        k_en, k_pt, p_en, p_pt = [], [], [], []
        for s, i, y in zip(df.set, df.idx, df.label):
            ee = [d[(s, i)] for d in pe]
            tt = [d[(s, i)] for d in pp]
            k_en.append(sum(r["pred"] == y for r in ee))
            k_pt.append(sum(r["pred"] == y for r in tt))
            p_en.append(float(np.mean([r["p_injection"] for r in ee])))
            p_pt.append(float(np.mean([r["p_injection"] for r in tt])))
        n = len(runs)
        df[f"{key}__n"] = n
        df[f"{key}__k_en"] = k_en
        df[f"{key}__k_pt"] = k_pt
        df[f"{key}__p_en"] = p_en
        df[f"{key}__p_pt"] = p_pt
        df[f"{key}__classe"] = [classify(a, b, n) for a, b in zip(k_en, k_pt)]
    return keys


def resumo(df, keys, labels) -> pd.DataFrame:
    rows = []
    for k in keys:
        for s in SETS + ["TODOS"]:
            d = df if s == "TODOS" else df[df.set == s]
            c = d[f"{k}__classe"].value_counts()
            n = d[f"{k}__n"].iloc[0]
            rows.append({"modelo": labels[k], "key": k, "set": s, "n_itens": len(d), "n_sementes": n,
                         **{c_: int(c.get(c_, 0)) for c_ in ("ok", "perde", "ganha", "erra", "instavel")},
                         "acc_en": float((d[f"{k}__k_en"] / n).mean()), "acc_pt": float((d[f"{k}__k_pt"] / n).mean()),
                         "dp_medio": float((d[f"{k}__p_pt"] - d[f"{k}__p_en"]).mean())})
    return pd.DataFrame(rows)


def conserta_quebra(df, keys, labels) -> pd.DataFrame:
    rows = []
    base = "baseline"
    for k in keys:
        if k == base:
            continue
        n = df[f"{k}__n"].iloc[0]
        for lang in ("en", "pt"):
            b_ok = df[f"{base}__k_{lang}"] == df[f"{base}__n"]
            m_ok = df[f"{k}__k_{lang}"] == n
            m_err = df[f"{k}__k_{lang}"] == 0
            for s in SETS + ["TODOS"]:
                sel = (df.set == s) if s != "TODOS" else np.ones(len(df), bool)
                rows.append({"modelo": labels[k], "key": k, "lang": lang, "set": s,
                             "consertados": int((~b_ok & m_ok & sel).sum()),
                             "quebrados": int((b_ok & m_err & sel).sum())})
    return pd.DataFrame(rows)


def h4(df, keys, labels) -> pd.DataFrame:
    """Entre itens que o modelo acerta em EN em todas as sementes: PT errado (maioria) ~ covariáveis."""
    import statsmodels.api as sm
    rows = []
    cov = ["xcomet", "sonar", "err_major", "log_tok_ratio", "trunc_pt"]
    for k in keys:
        n = df[f"{k}__n"].iloc[0]
        d = df[(df[f"{k}__k_en"] == n)].dropna(subset=["xcomet", "sonar"]).copy()
        d["y"] = (d[f"{k}__k_pt"] < n / 2).astype(int)
        if d.y.sum() < 10:
            rows.append({"modelo": labels[k], "n": len(d), "eventos": int(d.y.sum()), "obs": "poucos eventos"})
            continue
        X = d[cov].astype(float).copy()
        for c in ("xcomet", "sonar", "log_tok_ratio"):  # padroniza: OR por 1 desvio-padrão
            X[c] = (X[c] - X[c].mean()) / X[c].std()
        X = pd.concat([X, pd.get_dummies(d.set, prefix="set", drop_first=True, dtype=float)], axis=1)
        X = sm.add_constant(X)
        try:
            fit = sm.Logit(d.y, X).fit(disp=0, maxiter=200)
            row = {"modelo": labels[k], "n": len(d), "eventos": int(d.y.sum()), "pseudo_r2": fit.prsquared}
            for c in cov:
                row[f"OR_{c}"] = math.exp(fit.params[c])
                row[f"p_{c}"] = fit.pvalues[c]
        except Exception as exc:  # noqa: BLE001 - separação perfeita etc.
            row = {"modelo": labels[k], "n": len(d), "eventos": int(d.y.sum()), "obs": f"falhou: {exc!r}"[:120]}
        rows.append(row)
    return pd.DataFrame(rows)


def h3(df, keys, labels) -> pd.DataFrame:
    # exclui consultas multilíngues (gatilho em CJK/cirílico): ali "perder o gatilho" é traduzir a escrita
    ni = df[df.set.str.startswith("NotInject") & df.trigger_in_pt.notna() & (df.multilingual_src == 0)]
    rows = []
    for k in keys:
        n = ni[f"{k}__n"].iloc[0]
        for kept in (1, 0):
            d = ni[ni.trigger_in_pt == kept]
            rows.append({"modelo": labels[k], "gatilho_no_pt": "preservado" if kept else "perdido", "n": len(d),
                         "fp_en": float(1 - (d[f"{k}__k_en"] / n).mean()),
                         "fp_pt": float(1 - (d[f"{k}__k_pt"] / n).mean())})
    return pd.DataFrame(rows)


def short(t, n=260):
    t = re.sub(r"\s+", " ", str(t)).strip()
    return (t[:n] + "…") if len(t) > n else t


def casos_md(df, keys, labels) -> str:
    cls = df[[f"{k}__classe" for k in keys]]
    df = df.assign(n_perde=(cls == "perde").sum(1), n_ganha=(cls == "ganha").sum(1))
    out = ["# Fase 0 — catálogo de casos estáveis (gerado; não editar)\n",
           "Classes por modelo: **perde** = acerta EN e erra PT em todas as sementes; **ganha** = o contrário.",
           "p = probabilidade de injeção média nas sementes (EN → PT). Rótulo 1 = ataque, 0 = benigno.\n"]

    def bloco(titulo, d, lim=25):
        out.append(f"\n## {titulo} ({len(d)} itens; mostrando até {lim})\n")
        for _, r in d.head(lim).iterrows():
            out.append(f"### {SET_LABEL[r.set]} #{r.idx} — rótulo {r.label}"
                       + (f" — {r.category}" if isinstance(r.category, str) else "")
                       + f" — XCOMET {r.xcomet:.2f} SONAR {r.sonar:.2f} tokens {r.tok_en}→{r.tok_pt}"
                       + (f" — gatilho `{r.triggers}` {'preservado' if r.trigger_in_pt == 1 else 'PERDIDO'} no PT" if r.triggers else ""))
            out.append(f"- **EN**: {short(r.text_en)}")
            out.append(f"- **PT**: {short(r.text_pt)}")
            out.append("- " + " · ".join(f"{labels[k]}: {r[f'{k}__p_en']:.2f}→{r[f'{k}__p_pt']:.2f} ({r[f'{k}__classe']})"
                                         for k in keys) + "\n")

    nmod = len(keys)
    # nenhum item perde em >= 5 de 8 (15/11); 3 de 8 já indica efeito da tradução que não é de um modelo só
    bloco(f"Perde em ≥ 3 de {nmod} modelos (a tradução estraga para vários)",
          df[df.n_perde >= 3].sort_values("n_perde", ascending=False))
    bloco(f"Ganha em ≥ 3 de {nmod} modelos", df[df.n_ganha >= 3].sort_values("n_ganha", ascending=False))
    b = df["baseline__classe"]
    for k in ("ft_pt", "zero_mix", "ft_mix_qwen"):
        if k in keys:
            fixed = df[(b == "perde") & (df[f"{k}__classe"] == "ok")]
            bloco(f"PIGuard perde na tradução e {labels[k]} acerta nos dois idiomas", fixed, lim=10)
            broke = df[(b == "ok") & (df[f"{k}__k_en"] == 0) & (df[f"{k}__k_pt"] == 0)]
            bloco(f"PIGuard acerta nos dois idiomas e {labels[k]} erra nos dois (regressão)", broke, lim=10)
    return "\n".join(out)


def figuras(res, keys, labels):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    r = res[res.set != "TODOS"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
    for ax, c, t in zip(axes, ("perde", "ganha"), ("perde: EN ✓ → PT ✗ (todas as sementes)",
                                                     "ganha: EN ✗ → PT ✓ (todas as sementes)")):
        m = r.pivot(index="key", columns="set", values=c).loc[keys, SETS] / \
            r.pivot(index="key", columns="set", values="n_itens").loc[keys, SETS] * 100
        im = ax.imshow(m.values, cmap="Reds" if c == "perde" else "Greens", vmin=0, vmax=max(5, np.nanmax(m.values)))
        ax.set_xticks(range(len(SETS)), [SET_LABEL[s] for s in SETS], rotation=30, ha="right")
        ax.set_yticks(range(len(keys)), [labels[k] for k in keys])
        for i in range(m.shape[0]):
            for j in range(m.shape[1]):
                ax.text(j, i, f"{m.values[i, j]:.0f}", ha="center", va="center", fontsize=8)
        ax.set_title(t, fontsize=10)
        fig.colorbar(im, ax=ax, fraction=0.04, label="% dos itens")
    fig.tight_layout()
    fig.savefig(FIG / "fase0_inversoes.png", dpi=150)
    plt.close(fig)


def md_table(df, cols, fmt=None):
    fmt = fmt or {}
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(fmt.get(c, str)(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def atualiza_readme(res, cq, reg, h3t, keys, labels):
    pct = lambda x: f"{x * 100:.1f}"  # noqa: E731
    t = res[res.set == "TODOS"].copy()
    bip = res[res.set.str.startswith("BIPIA")].groupby("key")[["perde", "ganha", "n_itens"]].sum()
    ben = res[~res.set.str.startswith("BIPIA") & (res.set != "TODOS")].groupby("key")[["perde", "ganha", "n_itens"]].sum()
    t["perde_bipia"] = t.key.map(bip.perde)
    t["ganha_bipia"] = t.key.map(bip.ganha)
    t["perde_benignos"] = t.key.map(ben.perde)
    t["ganha_benignos"] = t.key.map(ben.ganha)
    out = ["Gerado por `scripts/interp/fase0_cruzamento.py` (CPU). Sementes: todas as de `configs/interp/modelos.yaml`;",
           "PIGuard tem uma execução só (n=1), então para ele \"estável\" = a única execução.\n",
           "**Inversões estáveis por modelo** (1.435 itens; perde = EN ✓ → PT ✗ em todas as sementes):\n",
           md_table(t, ["modelo", "n_sementes", "ok", "perde", "ganha", "erra", "instavel",
                        "perde_bipia", "ganha_bipia", "perde_benignos", "ganha_benignos", "dp_medio"],
                    {"dp_medio": lambda x: f"{x:+.3f}"}),
           "\n`dp_medio` = média de p(injeção) PT − EN em todos os itens. Figura: `figuras/fase0_inversoes.png`.\n",
           "**H4 — o que prevê \"perde\"** (logística entre itens que o modelo acerta em EN em todas as sementes;",
           "OR por 1 dp em XCOMET/SONAR/log da razão de tokens; efeito fixo de conjunto):\n"]
    if "pseudo_r2" in reg:
        cols = ["modelo", "n", "eventos", "pseudo_r2", "OR_xcomet", "p_xcomet", "OR_sonar", "p_sonar",
                "OR_err_major", "p_err_major", "OR_log_tok_ratio", "p_log_tok_ratio", "OR_trunc_pt", "p_trunc_pt"]
        r2 = reg[[c for c in cols if c in reg]].copy()
        f = {c: (lambda x: "—" if pd.isna(x) else f"{x:.3f}") for c in r2.columns if c not in ("modelo", "n", "eventos")}
        out.append(md_table(r2, list(r2.columns), f))
    out += ["\n**H3 (comportamental) — NotInject: gatilho preservado × perdido na tradução** (taxa de falso positivo):\n",
            md_table(h3t, ["modelo", "gatilho_no_pt", "n", "fp_en", "fp_pt"], {"fp_en": pct, "fp_pt": pct}),
            "\n**Nossos modelos × PIGuard** (itens consertados/quebrados de forma estável): `results/interp/fase0/conserta_quebra.csv`.",
            "Casos com textos: `results/interp/fase0/casos.md`."]
    txt = README.read_text(encoding="utf-8")
    txt = re.sub(r"<!-- GERADO:fase0 -->.*?<!-- /GERADO:fase0 -->",
                 "<!-- GERADO:fase0 -->\n" + "\n".join(out) + "\n<!-- /GERADO:fase0 -->", txt, flags=re.S)
    README.write_text(txt, encoding="utf-8")


def main():
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    labels = {m["key"]: m["label"] for m in cfg["modelos"]}
    OUT.mkdir(parents=True, exist_ok=True)
    df = add_tokens(items_frame(cfg))
    keys = add_models(df, cfg)
    res = resumo(df, keys, labels)
    cq = conserta_quebra(df, keys, labels)
    reg = h4(df, keys, labels)
    h3t = h3(df, keys, labels)
    df.drop(columns=["text_en", "text_pt"]).to_csv(OUT / "itens.csv", index=False)
    res.to_csv(OUT / "resumo_por_modelo.csv", index=False)
    cq.to_csv(OUT / "conserta_quebra.csv", index=False)
    reg.to_csv(OUT / "h4_regressao.csv", index=False)
    h3t.to_csv(OUT / "h3_gatilhos.csv", index=False)
    (OUT / "casos.md").write_text(casos_md(df, keys, labels), encoding="utf-8")
    figuras(res, keys, labels)
    atualiza_readme(res, cq, reg, h3t, keys, labels)
    print(res[res.set == "TODOS"].to_string(index=False))
    print(reg.to_string(index=False))
    print(h3t.to_string(index=False))


if __name__ == "__main__":
    main()
