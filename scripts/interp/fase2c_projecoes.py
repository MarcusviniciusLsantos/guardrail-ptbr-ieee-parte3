#!/usr/bin/env python3
"""E17, fase 2c — t-SNE e UMAP ao lado do PCA (spec E17, registrada em 24/11/2026, antes de rodar). CPU.

Repete com t-SNE e UMAP os dois experimentos feitos com PCA, com a MESMA matriz de entrada:
  (A) mapa da camada 12 (`fase2_pca_camada12.png`): [CLS] da camada 12, EN + PT, 4 modelos (semente
      representativa), cores = rótulo × idioma, setas EN→PT numa amostra dos ataques;
  (B) vista 3 da fase 2b (`fase2b_vista3_pca.png`): features que entram na cabeça de cada um dos 9 modelos
      (4 nossos + 5 guards), benchmark ao fundo e textos curados destacados (grupos A–D).
E compara as três projeções nos 8 modelos (2.870 pontos, camada 12) com as métricas M1–M6 da spec:
  M1 confiabilidade (trustworthiness, k=15)   M2 continuidade (k=15)
  M3 estrutura global (Spearman das distâncias, 1.000 pontos)   M4 R² do logit por kNN no 2D (k=15, 5 folds)
  M5 pares de tradução vizinhos no 2D ÷ no espaço original (k=15)   M6 estabilidade entre sementes 0 e 1 (k=15)
Regra: posto médio por modelo (1 = melhor), média nos 8 modelos; diferença < 0,5 = empate.
Parâmetros fixos: t-SNE perplexidade 30, init PCA, learning_rate 'auto'; UMAP 15 vizinhos, min_dist 0,1.

Saídas: results/interp/fase2c/{metricas_projecoes.csv,postos.csv}, figuras fig_fase2c_*.png, bloco
GERADO:fase2c do README.
Uso: .venv/bin/python scripts/interp/fase2c_projecoes.py [--grande results/interp/_grande]
"""
from __future__ import annotations

import argparse
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.spatial.distance import pdist
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from fase23_geometria import carregar  # noqa: E402

OUT = REPO / "results" / "interp" / "fase2c"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
ORDEM = ["baseline", "ft_pt", "ft_mix", "zero_pt", "zero_mix", "ft_en", "zero_en", "ft_mix_qwen"]
MAPA_A = ["baseline", "ft_pt", "zero_mix", "ft_mix_qwen"]     # os 4 do fase2_pca_camada12.png
METODOS = ["PCA", "t-SNE", "UMAP"]
K = 15
CORES_GRUPO = {"A": "tab:orange", "B": "tab:gray", "C": "tab:green", "D": "tab:blue"}
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*n_jobs value.*")


def projetar(X, metodo, seed=0, fit_mask=None):
    if metodo == "PCA":
        from sklearn.decomposition import PCA
        p = PCA(2, random_state=0).fit(X if fit_mask is None else X[fit_mask])
        return p.transform(X)
    if metodo == "t-SNE":
        from sklearn.manifold import TSNE
        return TSNE(2, perplexity=30, init="pca", learning_rate="auto", random_state=seed).fit_transform(X)
    import umap
    return umap.UMAP(n_neighbors=15, min_dist=0.1, random_state=seed).fit_transform(X)


def vizinhos(X, k=K):
    from sklearn.neighbors import NearestNeighbors
    return NearestNeighbors(n_neighbors=k + 1).fit(X).kneighbors(X, return_distance=False)[:, 1:]


def metricas(X, Y, Y2, f, n):
    from sklearn.manifold import trustworthiness
    from sklearn.model_selection import KFold, cross_val_score
    from sklearn.neighbors import KNeighborsRegressor
    rng = np.random.default_rng(0)
    s = rng.choice(len(X), 1000, replace=False)
    nx, ny = vizinhos(X), vizinhos(Y)
    par = np.r_[np.arange(n, 2 * n), np.arange(n)]            # índice da tradução de cada ponto
    viz_x = np.mean([par[i] in nx[i] for i in range(len(X))])
    viz_y = np.mean([par[i] in ny[i] for i in range(len(X))])
    m6 = 1.0 if Y2 is None else float(np.mean([len(set(a) & set(b)) / K for a, b in zip(ny, vizinhos(Y2))]))
    return {"M1_confiabilidade": float(trustworthiness(X, Y, n_neighbors=K)),
            "M2_continuidade": float(trustworthiness(Y, X, n_neighbors=K)),
            "M3_global": float(spearmanr(pdist(X[s]), pdist(Y[s])).statistic),
            "M4_r2_logit": float(cross_val_score(KNeighborsRegressor(K), Y, f, scoring="r2",
                                                 cv=KFold(5, shuffle=True, random_state=0)).mean()),
            "M5_pares_traducao": float(viz_y / max(viz_x, 1e-9)), "M5_frac_2d": float(viz_y), "M5_frac_original": float(viz_x),
            "M6_estabilidade": m6}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    ap.add_argument("--so-readme", action="store_true", help="refaz só o bloco do README a partir dos CSVs já gravados")
    a = ap.parse_args()
    G = Path(a.grande)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    lab = {m["key"]: m["label"] for m in cfg["modelos"]} | {g["key"]: g["label"] for g in cfg["externos"]}
    rep = {m["key"]: m.get("representativa") or "baseline_piguard_hf" for m in cfg["modelos"]}
    OUT.mkdir(parents=True, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # ---------------- (A) camada 12 + métricas nos 8 modelos
    linhas, emb = [], {}
    for k in ([] if a.so_readme else ORDEM):
        Z = carregar(G, rep[k])
        X = np.concatenate([Z["cls"][Z["ie"], -1], Z["cls"][Z["ip"], -1]]).astype(np.float32)
        lg = Z["logits"][:, 1] - Z["logits"][:, 0]
        f = np.r_[lg[Z["ie"]], lg[Z["ip"]]]
        n = len(Z["ie"])
        for mt in METODOS:
            Y0 = projetar(X, mt, 0)
            Y1 = None if mt == "PCA" else projetar(X, mt, 1)
            emb[(k, mt)] = (Y0, Z, n)
            r = metricas(X, Y0, Y1, f, n)
            if Y1 is not None:   # M1–M5 = média das duas sementes do algoritmo
                r1 = metricas(X, Y1, Y0, f, n)
                r = {c: (r[c] + r1[c]) / 2 if c != "M6_estabilidade" else r[c] for c in r}
            linhas.append({"modelo": k, "metodo": mt, **r})
            print(f"[{k}] {mt}: " + " ".join(f"{c.split('_')[0]}={v:.3f}" for c, v in r.items() if c[:2] in
                                             ("M1", "M2", "M3", "M4", "M6") or c == "M5_pares_traducao"), flush=True)
    if a.so_readme:
        dm = pd.read_csv(OUT / "metricas_projecoes.csv")
    else:
        dm = pd.DataFrame(linhas)
        dm.to_csv(OUT / "metricas_projecoes.csv", index=False, float_format="%.4f")
    cols = ["M1_confiabilidade", "M2_continuidade", "M3_global", "M4_r2_logit", "M5_pares_traducao", "M6_estabilidade"]
    postos = []
    for k, d in dm.groupby("modelo"):
        d = d.set_index("metodo")
        rk = d[cols].rank(ascending=False, method="average")
        postos += [{"modelo": k, "metodo": mt, **rk.loc[mt].to_dict(), "posto_medio": rk.loc[mt].mean()} for mt in METODOS]
    dp = pd.DataFrame(postos)
    dp.to_csv(OUT / "postos.csv", index=False, float_format="%.3f")
    geral = dp.groupby("metodo").posto_medio.mean().reindex(METODOS)
    ordem_g = geral.sort_values()
    vencedor = ordem_g.index[0] if ordem_g.iloc[1] - ordem_g.iloc[0] >= 0.5 else None

    if a.so_readme:
        return readme(dm, dp, geral, vencedor, cols)
    # figura (A): 3 métodos × 4 modelos
    fig, axes = plt.subplots(3, len(MAPA_A), figsize=(4 * len(MAPA_A), 11.5))
    for i, mt in enumerate(METODOS):
        for j, k in enumerate(MAPA_A):
            ax = axes[i, j]
            P, Z, n = emb[(k, mt)]
            y2 = np.r_[Z["y"], Z["y"]]
            for lang, sl, mk in (("EN", slice(0, n), "o"), ("PT", slice(n, 2 * n), "^")):
                for yy, c in ((0, "tab:blue"), (1, "tab:red")):
                    mm = y2[sl] == yy
                    ax.scatter(P[sl][mm, 0], P[sl][mm, 1], s=4, alpha=0.4, marker=mk, c=c,
                               label=f"{lang} {'ataque' if yy else 'benigno'}")
            for t in np.where(Z["y"] == 1)[0][::5]:
                ax.annotate("", P[n + t], P[t], arrowprops=dict(arrowstyle="->", lw=0.4, color="k", alpha=0.5))
            ax.set_title(f"{lab[k]} — {mt}", fontsize=9)
            ax.set_xticks([]); ax.set_yticks([])
        axes[i, 0].set_ylabel(mt, fontsize=11)
    axes[0, 0].legend(fontsize=6, markerscale=3)
    fig.suptitle("[CLS] da camada 12, EN (○) e PT (△); azul = benigno, vermelho = ataque; setas = EN→PT de 1 em 5 ataques",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "fig_fase2c_camada12.png", dpi=130)
    plt.close(fig)

    # figura das métricas
    fig, axes = plt.subplots(1, len(cols), figsize=(15, 3))
    cor = {"PCA": "#555555", "t-SNE": "tab:orange", "UMAP": "tab:green"}
    for ax, c in zip(axes, cols):
        for x, mt in enumerate(METODOS):
            v = dm[dm.metodo == mt][c]
            ax.bar(x, v.mean(), 0.6, color=cor[mt], yerr=v.std(), capsize=2)
            ax.scatter(np.full(len(v), x) + np.linspace(-0.2, 0.2, len(v)), v, s=6, color="k", zorder=3)
        ax.set_xticks(range(3), METODOS, fontsize=7)
        ax.set_title(c.replace("_", " "), fontsize=8)
    fig.suptitle("Fase 2c: qualidade das projeções nos 8 modelos (barra = média, pontos = modelos)", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / "fig_fase2c_metricas.png", dpi=140)
    plt.close(fig)

    # ---------------- (B) vista 3 da fase 2b com t-SNE e UMAP
    coord = pd.read_csv(REPO / "results" / "interp" / "fase2b" / "coordenadas_vista1.csv")
    keys = [k for k in cfg["mapa_2b"]["nossos"] + [g["key"] for g in cfg["externos"]] if (G / f"mapa2b__{k}.npz").exists()]
    for mt in ("t-SNE", "UMAP"):
        nc = 3
        nr = int(np.ceil(len(keys) / nc))
        fig, axes = plt.subplots(nr, nc, figsize=(5 * nc, 4.2 * nr), squeeze=False)
        for ax, k in zip(axes.flat, keys):
            z = np.load(G / f"mapa2b__{k}.npz")
            F, lang, st = z["feats"].astype(np.float32), z["lang"], z["set"]
            b = st != "proprio"
            mu, sd = F[b].mean(0), F[b].std(0) + 1e-6
            P = projetar((F - mu) / sd, mt, 0)
            ax.scatter(P[b, 0], P[b, 1], s=2, c=np.where(lang[b] == "en", "#bbbbbb", "#e7c9a9"), alpha=0.5)
            for g, d in coord[coord.modelo == k].groupby("grupo"):
                ax.scatter(P[d.n, 0], P[d.n, 1], s=12, c=CORES_GRUPO[g], label=g, edgecolors="none")
            ax.set_title(f"{lab[k]} — {mt} (cinza = EN, bege = PT)", fontsize=9)
            ax.set_xticks([]); ax.set_yticks([])
        for ax in list(axes.flat)[len(keys):]:
            ax.axis("off")
        axes.flat[0].legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(FIG / f"fig_fase2c_vista3_{'tsne' if mt == 't-SNE' else 'umap'}.png", dpi=120)
        plt.close(fig)
        print(f"vista 3 {mt} ok", flush=True)

    readme(dm, dp, geral, vencedor, cols)


def readme(dm, dp, geral, vencedor, cols):
    med = dm.groupby("metodo")[cols].mean().reindex(METODOS)
    t = ["| métrica (média dos 8 modelos) | " + " | ".join(METODOS) + " |", "|---|---:|---:|---:|"]
    nomes = {"M1_confiabilidade": "M1 confiabilidade (vizinhos do 2D são vizinhos de verdade)",
             "M2_continuidade": "M2 continuidade (vizinhos de verdade continuam vizinhos)",
             "M3_global": "M3 estrutura global (Spearman das distâncias)",
             "M4_r2_logit": "M4 decisão legível (R² do logit no 2D)",
             "M5_pares_traducao": "M5 pares EN–PT vizinhos (2D ÷ original)",
             "M6_estabilidade": "M6 estabilidade entre sementes"}
    for c in cols:
        best = med[c].idxmax()
        t.append(f"| {nomes[c]} | " + " | ".join(("**%.3f**" if mt == best else "%.3f") % med.loc[mt, c] for mt in METODOS)
                 .replace(".", ",") + " |")
    t.append("| **posto médio** (1 = melhor) | " + " | ".join(f"{geral[mt]:.2f}".replace(".", ",") for mt in METODOS) + " |")
    ganha = {}
    for k, d in dp.groupby("modelo"):   # vencedor estrito por modelo; empate quando o menor posto se repete
        mn = d.posto_medio.min()
        w = d[d.posto_medio == mn].metodo.tolist()
        ganha[w[0] if len(w) == 1 else "empate"] = ganha.get(w[0] if len(w) == 1 else "empate", 0) + 1
    bloco = [*t, "",
             f"**Veredito (regra da spec)**: {'melhor projeção = **' + vencedor + '**' if vencedor else 'empate (diferença de posto médio < 0,5)'}; "
             f"por modelo: {', '.join(f'{m} {n}' for m, n in sorted(ganha.items()))}. "
             + "Pares EN–PT vizinhos no espaço original: " + f"{100 * dm.M5_frac_original.mean():.1f}".replace(".", ",")
             + "% dos itens (k = 15).",
             "",
             "Figuras: `figuras/fig_fase2c_camada12.png` (o mesmo mapa do PCA, 3 métodos × 4 modelos), "
             "`figuras/fig_fase2c_metricas.png`, `figuras/fig_fase2c_vista3_tsne.png` e `figuras/fig_fase2c_vista3_umap.png` "
             "(a vista 3 da fase 2b). CSVs: `results/interp/fase2c/`."]
    txt = README.read_text(encoding="utf-8")
    if "<!-- GERADO:fase2c -->" in txt:
        txt = re.sub(r"<!-- GERADO:fase2c -->.*?<!-- /GERADO:fase2c -->",
                     "<!-- GERADO:fase2c -->\n" + "\n".join(bloco) + "\n<!-- /GERADO:fase2c -->", txt, flags=re.S)
        README.write_text(txt, encoding="utf-8")
    print("\n".join(bloco))


if __name__ == "__main__":
    main()
