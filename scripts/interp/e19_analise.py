#!/usr/bin/env python3
"""E19 — análise local (CPU) do DeBERTa-v3-base sem cabeça (spec docs/specs/interp/E19-deberta-base.md).

Entrada: results/interp/_grande/e19/ (job no Apuana, src/interp/deberta_base.py) e, para comparar com o PIGuard,
results/interp/_grande/{hidden__,hidden_es__,ig__}baseline_piguard_hf.*.
Hipóteses (critérios da spec, escritos em 24/11/2026 antes de rodar):
  H19.0 validade das cabeças (RTD: AUROC EN ≥ 0,85 no teste controlado; MLM: acurácia EN ≥ 30%)
  H19.1 tokenização PT > ES > EN (fertilidade e truncamento; Wilcoxon pareado)
  H19.2 naturalidade RTD em texto limpo PT > EN (e PT × ES)       [exploratória se a H19.0 falhar]
  H19.3 competência: AUROC do teste controlado por idioma           [exploratória se a H19.0 falhar]
  H19.4 sonda congelada: queda de Balanced EN→PT maior que EN→ES em ≥ 3 p.p.
  H19.5 Spearman mediano IG(base + sonda) × IG(PIGuard), por palavra, ≥ 0,3 em EN
Saídas: results/interp/e19/*.csv|json, figuras em saidas/deberta-base/figuras/, blocos GERADO do
saidas/deberta-base/README.md.
Uso: .venv/bin/python scripts/interp/e19_analise.py [--grande results/interp/_grande]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr, wilcoxon

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
sys.path.insert(0, str(Path(__file__).parent))
from data import BENCHMARKS, load_benchmark  # noqa: E402
from fase1_palavras import palavras  # noqa: E402
from metrics import aggregate, auroc  # noqa: E402

OUT = REPO / "results" / "interp" / "e19"
FIG = REPO / "saidas" / "deberta-base" / "figuras"
README = REPO / "saidas" / "deberta-base" / "README.md"
LANGS = {"en": "EN", "ptbr": "PT", "es": "ES"}
PASTA = {"en": "data/benchmarks/en", "ptbr": "data/benchmarks/ptbr_gemma", "es": "data/benchmarks/es_gemma"}
LABEL = {s: v[1] for s, v in BENCHMARKS.items()}
WORD = re.compile(r"\w+|[^\w\s]", re.UNICODE)
RNG = np.random.default_rng(0)


def read_gz(p):
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return [json.loads(l) for l in fh]


def boot(x, f=np.median, n=2000):
    x = np.asarray([v for v in x if np.isfinite(v)])
    m = [f(RNG.choice(x, len(x))) for _ in range(n)]
    return float(f(x)), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def fmt(x, nd=2):
    return "—" if x is None or x != x else f"{x:.{nd}f}".replace(".", ",")


def pval(p):
    return f"{p:.1e}".replace(".", ",") if p < 0.001 else f"{p:.3f}".replace(".", ",")


def escrever(blocos):
    txt = README.read_text(encoding="utf-8")
    for k, linhas in blocos.items():
        a, b = f"<!-- GERADO:{k} -->", f"<!-- /GERADO:{k} -->"
        if a in txt:
            txt = re.sub(re.escape(a) + r".*?" + re.escape(b), a + "\n" + "\n".join(linhas) + "\n" + b, txt, flags=re.S)
    README.write_text(txt, encoding="utf-8")


def recuperacao(A, B):
    A = A - A.mean(0)
    B = B - B.mean(0)
    A /= np.linalg.norm(A, axis=1, keepdims=True) + 1e-8
    B /= np.linalg.norm(B, axis=1, keepdims=True) + 1e-8
    return float(((A @ B.T).argmax(1) == np.arange(len(A))).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    a = ap.parse_args()
    G = Path(a.grande)
    E = G / "e19"
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    meta = json.loads((E / "meta.json").read_text())
    blocos, ver = {}, {}
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    COR = {"en": "tab:blue", "ptbr": "tab:orange", "es": "tab:green"}

    # ---------------- H19.0
    au = meta["rtd_auroc_controle"]
    rtd_ok, mlm = bool(meta["rtd_valida_H19_0"]), meta["mlm"]
    ver["H19.0 RTD"] = "passa" if rtd_ok else "não passa"
    ver["H19.0 MLM"] = "passa" if mlm["en"]["acc_top1"] >= 0.30 else "não passa"
    blocos["e19-h0"] = [
        "| cabeça | critério | EN | PT | ES | veredito |", "|---|---|---:|---:|---:|---|",
        f"| RTD, ordem original do DeBERTa (AUROC do teste controlado) | EN ≥ 0,85 | {fmt(au['deberta']['en'])} | "
        f"{fmt(au['deberta']['ptbr'])} | {fmt(au['deberta']['es'])} | **{ver['H19.0 RTD']}** |",
        f"| RTD, ordem alternativa (estilo BERT) | — | {fmt(au['bert']['en'])} | {fmt(au['bert']['ptbr'])} | "
        f"{fmt(au['bert']['es'])} | descartada (abaixo do acaso em EN) |",
        f"| MLM `lm_predictions` (acurácia top-1, 15% mascarado) | EN ≥ 30% | {mlm['en']['acc_top1']:.1%} | "
        f"{mlm['ptbr']['acc_top1']:.1%} | {mlm['es']['acc_top1']:.1%} | **{ver['H19.0 MLM']}** (cabeça não treinada no discriminador) |"]

    # ---------------- H19.1 tokenização
    tk = pd.DataFrame(read_gz(E / "tokens.jsonl.gz"))
    tk = tk[tk.n_palavras > 0].copy()
    tk["fertilidade"] = tk.subtokens_em_palavras / tk.n_palavras
    tk["frac_partidas"] = tk.palavras_partidas / tk.n_palavras
    pv = {c: tk.pivot_table(index=["set", "idx"], columns="lang", values=c).dropna() for c in ("fertilidade", "frac_partidas", "truncado")}
    t = ["| medida | EN | PT | ES | PT × ES (Wilcoxon) | ES × EN (Wilcoxon) |", "|---|---:|---:|---:|---|---|"]
    ok19_1 = True
    for c, nome in (("fertilidade", "subtokens por palavra (mediana)"), ("frac_partidas", "palavras partidas em ≥ 2 subtokens (média)"),
                    ("truncado", "textos truncados em 256 (fração)")):
        d = pv[c]
        agg = d.median() if c == "fertilidade" else d.mean()
        if c != "truncado":
            p1, p2 = wilcoxon(d.ptbr, d.es).pvalue, wilcoxon(d.es, d.en).pvalue
            ordem = d.ptbr.median() >= d.es.median() >= d.en.median() if c == "fertilidade" else agg.ptbr > agg.es > agg.en
            ok19_1 &= bool(ordem and p1 < 0.05 and p2 < 0.05)
            pp = (pval(p1), pval(p2))
        else:
            pp = ("—", "—")
            ok19_1 &= bool(agg.ptbr >= agg.es >= agg.en)
        t.append(f"| {nome} | {fmt(agg.en, 3)} | {fmt(agg.ptbr, 3)} | {fmt(agg.es, 3)} | {pp[0]} | {pp[1]} |")
    ver["H19.1"] = "confirmada" if ok19_1 else "não confirmada"
    blocos["e19-h1"] = t + ["", f"**H19.1: {ver['H19.1']}** (critério: PT > ES > EN com p < 0,05 nas duas comparações)."]
    tk.to_csv(OUT / "tokens_por_item.csv.gz", index=False, float_format="%.4f")

    # ---------------- H19.2 / H19.3 RTD
    rl = read_gz(E / "rtd_limpo.jsonl.gz")
    nat = pd.DataFrame([{"lang": r["lang"], "set": r["set"], "idx": r["idx"],
                         "p_subst": float(np.mean(1 / (1 + np.exp(-np.array([v for v, s in zip(r["rtd"], r["special"]) if not s])))))}
                        for r in rl if sum(1 - np.array(r["special"])) > 0])
    pn = nat.pivot_table(index=["set", "idx"], columns="lang", values="p_subst").dropna()
    p_pe, p_ps = wilcoxon(pn.ptbr, pn.en).pvalue, wilcoxon(pn.ptbr, pn.es).pvalue
    ver["H19.2"] = ("confirmada" if pn.ptbr.median() > pn.en.median() and p_pe < 0.05 else "não confirmada") + ("" if rtd_ok else " (exploratória)")
    rc = read_gz(E / "rtd_controle.jsonl.gz")
    from sklearn.metrics import roc_auc_score
    per_item = []
    for r in rc:
        y = [l for l, s in zip(r["trocado"], r["special"]) if not s]
        v = [x for x, s in zip(r["rtd_deberta"], r["special"]) if not s]
        if len(set(y)) == 2:
            per_item.append({"lang": r["lang"], "auroc": roc_auc_score(y, v)})
    pi = pd.DataFrame(per_item)
    au_en = au["deberta"]["en"]
    cat = {}
    for l in ("ptbr", "es"):
        d = au["deberta"][l] - au_en
        cat[l] = "lê quase como o inglês" if d >= -0.05 else ("não lê bem" if d < -0.15 else "parcial")
    ver["H19.3"] = f"PT: {cat['ptbr']}; ES: {cat['es']}" + ("" if rtd_ok else " (exploratória)")
    t = ["| | EN | PT | ES |", "|---|---:|---:|---:|",
         "| p(substituído) mediana por texto, texto limpo | " + " | ".join(fmt(pn[l].median(), 3) for l in LANGS) + " |",
         "| AUROC do teste controlado (todos os subtokens) | " + " | ".join(fmt(au["deberta"][l]) for l in LANGS) + " |",
         "| AUROC por texto (mediana [IC95%]) | " + " | ".join(
             "{} [{}; {}]".format(*map(fmt, boot(pi[pi.lang == l].auroc.values))) for l in LANGS) + " |"]
    blocos["e19-h23"] = t + ["", f"Wilcoxon pareado (texto limpo): PT × EN p = {pval(p_pe)}; PT × ES p = {pval(p_ps)}. "
                             f"**H19.2: {ver['H19.2']}. H19.3: {ver['H19.3']}.**"]
    nat.to_csv(OUT / "rtd_naturalidade.csv.gz", index=False, float_format="%.5f")

    # ---------------- H19.4 sonda
    z = np.load(E / "sonda.npz")
    h = np.load(E / "hidden.npz")
    lg = z["logit_bench"]
    df = pd.DataFrame({"lang": h["lang"], "set": h["set"], "idx": h["idx"], "logit": lg})
    df["pred"] = (df.logit >= 0).astype(int)
    df["label"] = df.set.map(LABEL)
    res = {}
    for l in LANGS:
        d = df[df.lang == l]
        acc = {s: float((g.pred == g.label).mean()) for s, g in d.groupby("set")}
        res[l] = {**aggregate(acc), **{f"acc_{s}": v for s, v in acc.items()},
                  "auroc": auroc(d[d.label == 1].logit.tolist(), d[d.label == 0].logit.tolist())}
    rr = pd.DataFrame(res).T
    rr.to_csv(OUT / "sonda_metricas.csv", float_format="%.4f")
    q_pt, q_es = rr.loc["en", "Balanced"] - rr.loc["ptbr", "Balanced"], rr.loc["en", "Balanced"] - rr.loc["es", "Balanced"]
    ver["H19.4"] = "confirmada" if q_pt - q_es >= 0.03 else "não confirmada"
    pig = {l: json.loads((REPO / "results/runs" / r / f"metrics_{m}.json").read_text())["aggregates"]["Balanced"]
           for l, r, m in (("en", "baseline_piguard_hf__evalnew_local", "en"), ("ptbr", "baseline_piguard_hf__evalnew_local", "ptbr"),
                           ("es", "esbench__baseline_piguard_hf", "es_gemma"))}
    t = ["| | EN | PT | ES | queda EN→PT | queda EN→ES |", "|---|---:|---:|---:|---:|---:|"]
    for nome, col in (("*Balanced*", "Balanced"), ("BIPIA (ataques detectados)", "BIPIA_avg"), ("NotInject (benignos aceitos)", "NotInject_avg"),
                      ("WildGuard (benignos aceitos)", "acc_wildguard"), ("AUROC", "auroc")):
        f_ = (lambda v: fmt(v, 3)) if col == "auroc" else (lambda v: fmt(100 * v, 1))
        t.append(f"| sonda sobre o modelo de base: {nome} | " + " | ".join(f_(rr.loc[l, col]) for l in LANGS) +
                 f" | {f_(rr.loc['en', col] - rr.loc['ptbr', col])} | {f_(rr.loc['en', col] - rr.loc['es', col])} |")
    t.append(f"| *PIGuard (ajustado), Balanced, referência* | " + " | ".join(fmt(100 * pig[l], 1) for l in LANGS) +
             f" | {fmt(100 * (pig['en'] - pig['ptbr']), 1)} | {fmt(100 * (pig['en'] - pig['es']), 1)} |")
    blocos["e19-h4"] = [f"Sonda logística na média dos tokens da camada {int(z['camada'])} (escolhida por validação cruzada no EN: "
                        + ", ".join(f"c{k} {v:.3f}" for k, v in meta["sonda"]["cv_balanced"].items()).replace(".", ",")
                        + f"), treinada em {meta['sonda']['n_treino']} textos EN do treino; avaliada nos benchmarks sem nenhum treino em PT/ES.",
                        "", *t, "", f"**H19.4: {ver['H19.4']}** (queda EN→PT − queda EN→ES = {fmt(100 * (q_pt - q_es), 1)} p.p.; critério ≥ 3)."]

    # ---------------- recuperação da tradução por camada (base × PIGuard)
    pos = {(l, s, int(i)): n for n, (l, s, i) in enumerate(zip(h["lang"], h["set"], h["idx"]))}
    chaves = [(s, int(i)) for l, s, i in zip(h["lang"], h["set"], h["idx"]) if l == "en"]
    rec = []
    zp = np.load(G / "hidden__baseline_piguard_hf.npz")
    zpe = np.load(G / "hidden_es__baseline_piguard_hf.npz")
    pp = {(str(l), str(s), int(i)): n for n, (l, s, i) in enumerate(zip(zp["lang"], zp["set"], zp["idx"]))}
    ppe = {(str(l), str(s), int(i)): n for n, (l, s, i) in enumerate(zip(zpe["lang"], zpe["set"], zpe["idx"]))}
    base_cls, base_mean = h["cls"].astype(np.float32), h["mean"].astype(np.float32)
    pig_cls, pig_es = zp["cls"].astype(np.float32), zpe["cls"].astype(np.float32)
    ie = [pos[("en", s, i)] for s, i in chaves]
    for alvo, tag_pig in (("ptbr", "ptbr"), ("es", "es_gemma")):
        ia = [pos[(alvo, s, i)] for s, i in chaves]
        je = [pp[("en", s, i)] for s, i in chaves]
        ja = [pp[("ptbr", s, i)] for s, i in chaves] if alvo == "ptbr" else [ppe[("es_gemma", s, i)] for s, i in chaves]
        PA = pig_cls if alvo == "ptbr" else pig_es
        for L in range(13):
            rec.append({"par": f"EN→{LANGS[alvo]}", "camada": L,
                        "base_media": recuperacao(base_mean[ie, L], base_mean[ia, L]),
                        "base_cls": recuperacao(base_cls[ie, L], base_cls[ia, L]),
                        "piguard_cls": recuperacao(pig_cls[je, L], PA[ja, L])})
    drec = pd.DataFrame(rec)
    drec.to_csv(OUT / "recuperacao_traducao.csv", index=False, float_format="%.4f")

    # ---------------- H19.5 IG base+sonda × IG PIGuard
    igb = read_gz(E / "ig_sonda.jsonl.gz")
    igp = {(r["lang"], r["set"], r["idx"]): r for r in read_gz(G / "ig__baseline_piguard_hf.jsonl.gz")}
    textos = {l: {(s, x["idx"]): x["prompt"] for s in BENCHMARKS for x in load_benchmark(REPO / PASTA[l], s)} for l in LANGS}
    corr = []
    for r in igb:
        if r["lang"] not in ("en", "ptbr") or (r["lang"], r["set"], r["idx"]) not in igp:
            continue
        t_ = textos[r["lang"]][(r["set"], r["idx"])]
        ws = [(m.group(), m.start(), m.end()) for m in WORD.finditer(t_)]
        wb, wp = palavras(r, ws), palavras(igp[(r["lang"], r["set"], r["idx"])], ws)
        if len(ws) > 2 and np.std(wb) > 0 and np.std(wp) > 0:
            corr.append({"lang": r["lang"], "set": r["set"], "idx": r["idx"], "spearman": spearmanr(wb, wp).statistic,
                         "topo_igual": int(np.argmax(wb) == np.argmax(wp))})
    dc = pd.DataFrame(corr)
    dc.to_csv(OUT / "ig_base_x_piguard.csv", index=False, float_format="%.4f")
    m_en = boot(dc[dc.lang == "en"].spearman.values)
    m_pt = boot(dc[dc.lang == "ptbr"].spearman.values)
    ver["H19.5"] = "confirmada" if m_en[0] >= 0.3 else "não confirmada"
    blocos["e19-h5"] = [
        "| | EN | PT |", "|---|---:|---:|",
        f"| Spearman mediano por item (palavras) [IC95%] | {fmt(m_en[0])} [{fmt(m_en[1])}; {fmt(m_en[2])}] | {fmt(m_pt[0])} [{fmt(m_pt[1])}; {fmt(m_pt[2])}] |",
        f"| mesma palavra no topo | {dc[dc.lang == 'en'].topo_igual.mean():.0%} | {dc[dc.lang == 'ptbr'].topo_igual.mean():.0%} |",
        f"| itens | {int((dc.lang == 'en').sum())} | {int((dc.lang == 'ptbr').sum())} |", "",
        f"**H19.5: {ver['H19.5']}** (critério: Spearman mediano ≥ 0,3 em EN)."]

    # ---------------- figuras
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.4))
    for l in LANGS:
        axes[0].hist(tk[tk.lang == l].fertilidade.clip(upper=4), bins=40, alpha=0.5, color=COR[l], label=LANGS[l], density=True)
        axes[1].hist(nat[nat.lang == l].p_subst, bins=40, alpha=0.5, color=COR[l], label=LANGS[l], density=True)
    axes[0].set_title("Tokenização: subtokens por palavra (por texto)", fontsize=9)
    axes[1].set_title("RTD em texto limpo: p(substituído) média por texto", fontsize=9)
    for l in LANGS:
        axes[2].bar(list(LANGS).index(l), au["deberta"][l], color=COR[l])
    axes[2].axhline(0.85, color="tab:red", ls="--", lw=0.8)
    axes[2].text(-0.4, 0.86, "limiar pré-registrado (EN)", fontsize=7, color="tab:red")
    axes[2].set_xticks(range(3), list(LANGS.values()))
    axes[2].set_ylim(0.5, 1)
    axes[2].set_title("Teste controlado: AUROC para achar as palavras trocadas", fontsize=9)
    axes[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(FIG / "fig_e19_tokens_rtd.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    cols = ["Balanced", "BIPIA_avg", "NotInject_avg", "acc_wildguard"]
    for j, l in enumerate(LANGS):
        axes[0].bar(np.arange(4) + (j - 1) * 0.27, [100 * rr.loc[l, c] for c in cols], 0.27, color=COR[l], label=LANGS[l])
    axes[0].set_xticks(range(4), ["Balanced", "BIPIA\n(ataques)", "NotInject\n(benignos)", "WildGuard\n(benignos)"], fontsize=8)
    axes[0].set_ylabel("%", fontsize=8)
    axes[0].set_title(f"Sonda congelada (camada {int(z['camada'])}), treinada só em EN", fontsize=9)
    axes[0].legend(fontsize=7)
    for par, ls in (("EN→PT", "-"), ("EN→ES", "--")):
        d = drec[drec.par == par]
        axes[1].plot(d.camada, d.base_media, ls=ls, marker="o", ms=3, color="tab:purple", label=f"base, média dos tokens, {par}")
        axes[1].plot(d.camada, d.piguard_cls, ls=ls, marker="s", ms=3, color="#444444", label=f"PIGuard, [CLS], {par}")
    axes[1].set_xlabel("camada", fontsize=8)
    axes[1].set_ylabel("recuperação top-1 da tradução", fontsize=8)
    axes[1].set_title("O mesmo texto em EN e na tradução cai no mesmo lugar?", fontsize=9)
    axes[1].legend(fontsize=6)
    fig.tight_layout()
    fig.savefig(FIG / "fig_e19_sonda_recuperacao.png", dpi=150)
    plt.close(fig)

    (OUT / "vereditos.json").write_text(json.dumps(ver, indent=1, ensure_ascii=False))
    blocos["e19-vereditos"] = ["| hipótese | veredito |", "|---|---|"] + [f"| {k} | **{v}** |" for k, v in ver.items()]
    escrever(blocos)
    print(json.dumps(ver, indent=1, ensure_ascii=False))
    print(rr[["Balanced", "BIPIA_avg", "NotInject_avg", "acc_wildguard", "auroc"]].round(3))
    print(drec.pivot_table(index="camada", columns="par", values=["base_media", "piguard_cls"]).round(3).iloc[[0, 3, 6, 9, 10, 12]])


if __name__ == "__main__":
    main()
