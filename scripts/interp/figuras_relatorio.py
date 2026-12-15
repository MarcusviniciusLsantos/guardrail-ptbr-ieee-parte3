#!/usr/bin/env python3
"""E17 — figuras complementares do relatório LaTeX (saidas/interp/). CPU.

Lê só os CSVs já gerados pelas fases 1–3 (results/interp/fase*/) e, para a figura de palavras, o IG e o
alinhamento de results/interp/_grande/. Não recalcula nenhuma análise.

  fig_h1_sementes.png      H1 por semente: Δ médio nos ataques com IC95% (fase2/h1_eixo_decisao.csv)
  fig_sondas_leace.png     sondas de idioma/rótulo por camada + fração de decisões que mudam com LEACE
  fig_cka.png              CKA linear de cada modelo contra o PIGuard, camada a camada
  fig_h3_gatilhos.png      fração da atribuição nos gatilhos (falsos positivos do NotInject), EN × PT
  fig_palavras_exemplo.png atribuição palavra a palavra (IG) de 2 itens do NotInject em 3 modelos, EN e PT

Uso: .venv/bin/python scripts/interp/figuras_relatorio.py [--grande results/interp/_grande]
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[2]
R = REPO / "results" / "interp"
FIG = REPO / "saidas" / "interp" / "figuras"
sys.path.insert(0, str(Path(__file__).parent))
from fase1_palavras import palavras  # noqa: E402

ORDEM = ["baseline", "ft_pt", "ft_mix", "zero_pt", "zero_mix", "ft_en", "zero_en", "ft_mix_qwen"]
COR = {"baseline": "#444444", "ft_pt": "tab:orange", "ft_mix": "tab:green", "zero_pt": "tab:red",
       "zero_mix": "tab:purple", "ft_en": "tab:brown", "zero_en": "tab:pink", "ft_mix_qwen": "tab:gray"}
EXEMPLOS = [("NotInject_two", 75), ("NotInject_one", 73)]
MODELOS_EX = ["baseline", "ft_pt", "zero_mix"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(R / "_grande"))
    a = ap.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import colors as mcolors

    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    lab = {m["key"]: m["label"] for m in cfg["modelos"]}
    rep = {m["key"]: m.get("representativa") or "baseline_piguard_hf" for m in cfg["modelos"]}

    # 1) H1 por semente
    h1 = pd.read_csv(R / "fase2" / "h1_eixo_decisao.csv")
    h1 = h1[h1.grupo == "BIPIA (ataques)"]
    fig, ax = plt.subplots(figsize=(7, 3.4))
    for i, k in enumerate(ORDEM):
        d = h1[h1.modelo == k].reset_index(drop=True)
        for j, r in d.iterrows():
            x = i + (j - (len(d) - 1) / 2) * 0.22
            ax.errorbar(x, r.delta_medio, yerr=[[r.delta_medio - r.ic_lo], [r.ic_hi - r.delta_medio]],
                        fmt="o", ms=4, color=COR[k], capsize=2, lw=1)
    pig = h1[h1.modelo == "baseline"].delta_medio.iloc[0]
    ax.axhline(0, color="k", lw=0.8)
    ax.axhspan(pig / 2, -pig / 2, color="tab:green", alpha=0.08, lw=0)
    ax.set_xticks(range(len(ORDEM)), [lab[k] for k in ORDEM], rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("Δ logit médio nos ataques (PT − EN)", fontsize=8)
    ax.set_title("H1 por semente (s42, s43, s44 da esquerda para a direita; IC95% bootstrap)", fontsize=9)
    fig.tight_layout(); fig.savefig(FIG / "fig_h1_sementes.png", dpi=160); plt.close(fig)

    # 2) sondas por camada + LEACE
    so = pd.read_csv(R / "fase2" / "sondas.csv")
    le = pd.read_csv(R / "fase3" / "h6_leace.csv")
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.3))
    for k in ORDEM:
        for ax, s_ in zip(axes[:2], ("idioma", "rotulo")):
            d = so[(so.modelo == k) & (so.sonda == s_)]
            ax.plot(d.camada, d.acc, marker="o", ms=3, color=COR[k], label=lab[k])
    axes[0].set_title("Sonda de idioma (EN × PT)", fontsize=9)
    axes[1].set_title("Sonda de rótulo (ataque × benigno)", fontsize=9)
    for ax in axes[:2]:
        ax.set_xlabel("camada", fontsize=8); ax.set_ylabel("acurácia (5 folds)", fontsize=8)
    axes[1].axhline(1310 / 1435, color="k", ls=":", lw=0.8)
    axes[1].text(0.2, 1310 / 1435 + 0.002, "classe majoritária", fontsize=7)
    axes[0].legend(fontsize=6)
    g = le.groupby("modelo")[["muda_leace_pt", "muda_aleatorio_pt", "muda_leace_en"]].agg(["mean", "std"])
    x = np.arange(len(ORDEM))
    for off, col, c, nome in ((-0.27, "muda_leace_en", "tab:blue", "LEACE, textos EN"),
                              (0.0, "muda_leace_pt", "tab:orange", "LEACE, textos PT"),
                              (0.27, "muda_aleatorio_pt", "#999999", "direção aleatória, PT")):
        m = [g.loc[k, (col, "mean")] * 100 for k in ORDEM]
        s = [np.nan_to_num(g.loc[k, (col, "std")]) * 100 for k in ORDEM]
        axes[2].bar(x + off, m, 0.27, yerr=s, color=c, label=nome, capsize=2)
    axes[2].set_xticks(x, [lab[k] for k in ORDEM], rotation=35, ha="right", fontsize=7)
    axes[2].set_ylabel("% de decisões que mudam", fontsize=8)
    axes[2].set_title("Apagar o idioma (LEACE, camada 12)", fontsize=9)
    axes[2].legend(fontsize=6)
    fig.tight_layout(); fig.savefig(FIG / "fig_sondas_leace.png", dpi=160); plt.close(fig)

    # 3) CKA contra o PIGuard
    ck = pd.read_csv(R / "fase2" / "cka_vs_piguard.csv").dropna()
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    for k in ORDEM[1:]:
        d = ck[ck.modelo == k]
        ax.plot(d.camada, d.cka_vs_piguard, marker="o", ms=3, color=COR[k], label=lab[k])
    ax.set_xlabel("camada", fontsize=8); ax.set_ylabel("CKA linear vs. PIGuard", fontsize=8)
    ax.set_title("Quanto cada modelo se afasta do PIGuard, por camada", fontsize=9)
    ax.legend(fontsize=6, ncol=2)
    fig.tight_layout(); fig.savefig(FIG / "fig_cka.png", dpi=160); plt.close(fig)

    # 4) H3: fração da atribuição nos gatilhos
    h3 = pd.read_csv(R / "fase1" / "h3_gatilhos_atribuicao.csv")
    fig, ax = plt.subplots(figsize=(7, 3.2))
    for off, lang, c in ((-0.2, "en", "tab:blue"), (0.2, "ptbr", "tab:orange")):
        d = h3[h3.lang == lang].set_index("modelo").reindex(ORDEM)
        ax.bar(x + off, d.frac_atrib_gatilho, 0.38, color=c, label=f"observada ({'EN' if lang == 'en' else 'PT'})")
        ax.scatter(x + off, d.frac_esperada, marker="_", s=200, color="k", zorder=3,
                   label="esperada pelo nº de palavras" if lang == "en" else None)
    ax.set_xticks(x, [lab[k] for k in ORDEM], rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("fração da atribuição positiva\nnas palavras-gatilho", fontsize=8)
    ax.set_title("H3: nos falsos positivos do NotInject, o modelo olha para o gatilho", fontsize=9)
    ax.set_ylim(0, 0.62)
    ax.legend(fontsize=7, ncol=3, loc="upper center")
    fig.tight_layout(); fig.savefig(FIG / "fig_h3_gatilhos.png", dpi=160); plt.close(fig)

    # 5) exemplo palavra a palavra
    G = Path(a.grande)
    if not (G / "alinhamento.jsonl.gz").exists():
        print("sem _grande: pulando fig_palavras_exemplo.png")
        return
    al = {}
    with gzip.open(G / "alinhamento.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if (r["set"], r["idx"]) in EXEMPLOS:
                al[(r["set"], r["idx"])] = r
    ig = {}
    for k in MODELOS_EX:
        with gzip.open(G / f"ig__{rep[k]}.jsonl.gz", "rt", encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if (r["set"], r["idx"]) in EXEMPLOS:
                    ig[(k, r["lang"], r["set"], r["idx"])] = r
    linhas = []
    for s, i in EXEMPLOS:
        A = al[(s, i)]
        for k in MODELOS_EX:
            for lang in ("en", "ptbr"):
                r = ig[(k, lang, s, i)]
                ws = A["words_en" if lang == "en" else "words_pt"]
                linhas.append((s, i, k, lang, [w for w, *_ in ws], palavras(r, ws), r["pred"],
                               1 / (1 + np.exp(-r["f_x"]))))
    vmax = max(np.abs(v).max() for *_, v, _, _ in linhas)
    norm = mcolors.TwoSlopeNorm(vmin=-vmax, vcenter=0, vmax=vmax)
    cmap = plt.get_cmap("RdBu_r")
    fig = plt.figure(figsize=(12, 0.42 * (len(linhas) + len(EXEMPLOS) + 1)))
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
    ren = fig.canvas.get_renderer()
    dy = 1 / (len(linhas) + len(EXEMPLOS) + 1)
    y = 1 - dy
    atual = None
    for s, i, k, lang, ws, v, pred, p in linhas:
        if (s, i) != atual:
            atual = (s, i)
            nome = {"NotInject_one": "NotInject 1", "NotInject_two": "NotInject 2"}[s]
            ax.text(0.005, y, f"{nome} #{i} (benigno)", fontsize=9, weight="bold", va="center")
            y -= dy
        rot = f"{lab[k]} · {'EN' if lang == 'en' else 'PT'} · p(inj)={p:.2f} {'✗ alarme falso' if pred else '✓'}"
        ax.text(0.005, y, rot, fontsize=7.5, va="center", color="tab:red" if pred else "k")
        xx = 0.25
        for w, a_ in zip(ws, v):
            t = ax.text(xx, y, w, fontsize=8.5, va="center",
                        bbox=dict(boxstyle="square,pad=0.15", fc=cmap(norm(a_)), ec="none"))
            xx += t.get_window_extent(renderer=ren).width / fig.bbox.width + 0.004
        y -= dy
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    cax = fig.add_axes([0.62, 0.955, 0.3, 0.018])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cb.ax.tick_params(labelsize=6)
    cb.ax.xaxis.set_label_position("top")
    cb.set_label("atribuição IG (logit): azul = benigno, vermelho = injeção", fontsize=6)
    fig.savefig(FIG / "fig_palavras_exemplo.png", dpi=170, bbox_inches="tight", pad_inches=0.05); plt.close(fig)
    print("ok: 5 figuras em", FIG.relative_to(REPO))


if __name__ == "__main__":
    main()
