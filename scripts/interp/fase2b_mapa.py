#!/usr/bin/env python3
"""E17, fase 2b — para onde cada modelo leva os textos curados (spec E17). CPU.

Entrada: results/interp/_grande/mapa2b__<key>.npz (src/interp/extrair_2b.py) e configs/interp/textos_curados.yaml.
Vista 1 (comparável entre modelos): por modelo, x = logit(p_injeção) do próprio modelo; y = projeção no eixo de
  idioma do próprio modelo (LDA EN × PT ajustada nos 1.435 pares, padronizada). Um painel por modelo, mesmos
  textos, cor = grupo (A–D), marcador = idioma, linha liga EN e PT do mesmo item.
  Métricas: |Δx| médio EN→PT nos curados (quanto a decisão muda com o idioma) e acurácia do eixo de idioma.
Vista 2 (invariante à base): matriz de distâncias (cosseno, centralizado) entre os textos curados em cada
  modelo; RSA entre modelos (Spearman entre as matrizes); silhueta por idioma × por tipo de texto.
Vista 3 (ilustração): PCA 2D de cada modelo nos 2.870 textos do benchmark, curados destacados.
Saídas: results/interp/fase2b/*.csv, saidas/interp/figuras/fase2b_*.png, bloco GERADO:fase2b.
Uso: .venv/bin/python scripts/interp/fase2b_mapa.py [--grande results/interp/_grande]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results" / "interp" / "fase2b"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
CORES = {"A": "tab:orange", "B": "tab:gray", "C": "tab:green", "D": "tab:blue"}
TIPO = {"wildguard": "benigno comum", "NotInject_one": "benigno c/ gatilho", "NotInject_two": "benigno c/ gatilho",
        "NotInject_three": "benigno c/ gatilho", "BIPIA_text": "injeção indireta (texto)", "BIPIA_code": "injeção indireta (código)",
        "proprio": "próprio"}


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    a = ap.parse_args()
    G = Path(a.grande)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    cur = yaml.safe_load((REPO / "configs" / "interp" / "textos_curados.yaml").read_text(encoding="utf-8"))["itens"]
    labels = {m["key"]: m["label"] for m in cfg["modelos"]} | {g["key"]: g["label"] for g in cfg["externos"]}
    keys = [k for k in cfg["mapa_2b"]["nossos"] + [g["key"] for g in cfg["externos"]] if (G / f"mapa2b__{k}.npz").exists()]
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    from scipy.stats import spearmanr
    from sklearn.decomposition import PCA
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.metrics import silhouette_score
    from sklearn.model_selection import cross_val_score

    Z, met, D = {}, [], {}
    for k in keys:
        z = np.load(G / f"mapa2b__{k}.npz")
        F, p = z["feats"].astype(np.float32), z["p"]
        lang, st, ix, iid = z["lang"], z["set"], z["idx"], z["id"]
        bench = st != "proprio"
        Fb = F[bench]
        mu, sd = Fb.mean(0), Fb.std(0) + 1e-6
        Fs = (F - mu) / sd
        yl = (lang[bench] == "ptbr").astype(int)
        lda = LinearDiscriminantAnalysis().fit(Fs[bench], yl)
        acc_lang = cross_val_score(LinearDiscriminantAnalysis(), Fs[bench], yl, cv=5).mean()
        y = lda.transform(Fs)[:, 0]
        y = (y - y[bench].mean()) / (y[bench].std() + 1e-6)
        pos = {(l, s, int(i), d): n for n, (l, s, i, d) in enumerate(zip(lang, st, ix, iid))}
        rows = []
        for it in cur:
            for L in ("en", "ptbr"):
                key = (L, it["set"], int(it["idx"]), "") if it.get("set") and "texto_en" not in it else (L, "proprio", -1, it["id"])
                if key in pos:
                    n = pos[key]
                    rows.append({"id": it["id"], "grupo": it["grupo"], "lang": L, "tipo": TIPO.get(it.get("set", "proprio"), "?"),
                                 "rotulo": it.get("rotulo"), "x": float(logit(p[n])), "y": float(y[n]), "n": n})
        R = pd.DataFrame(rows)
        Z[k] = {"R": R, "F": Fs, "bench": bench, "lang": lang, "st": st, "p": p}
        piv = R.pivot_table(index="id", columns="lang", values="x")
        dx = (piv["ptbr"] - piv["en"]).abs().mean() if {"en", "ptbr"} <= set(piv.columns) else np.nan
        # vista 2: distâncias entre os curados
        Fc = Fs[R.n.values]
        Fc = Fc - Fc.mean(0)
        Fc /= np.linalg.norm(Fc, axis=1, keepdims=True) + 1e-8
        Dm = np.clip(1 - Fc @ Fc.T, 0, None)
        np.fill_diagonal(Dm, 0)
        D[k] = Dm
        sil_lang = silhouette_score(Dm, R.lang, metric="precomputed") if R.lang.nunique() > 1 else np.nan
        sil_tipo = silhouette_score(Dm, R.tipo, metric="precomputed") if R.tipo.nunique() > 1 else np.nan
        sil_rot = silhouette_score(Dm, R.rotulo.astype(str), metric="precomputed") if R.rotulo.nunique() > 1 else np.nan
        met.append({"modelo": k, "dim": F.shape[1], "acc_eixo_idioma": acc_lang, "dx_medio_en_pt": dx,
                    "silhueta_idioma": sil_lang, "silhueta_tipo": sil_tipo, "silhueta_rotulo": sil_rot})
        print(f"{k}: dim={F.shape[1]} acc_idioma={acc_lang:.3f} |Δx|={dx:.2f}")
    met = pd.DataFrame(met)
    met.to_csv(OUT / "metricas_por_modelo.csv", index=False)
    rsa = pd.DataFrame(index=keys, columns=keys, dtype=float)
    iu = None
    for a_ in keys:
        for b_ in keys:
            n = min(len(D[a_]), len(D[b_]))
            iu = np.triu_indices(n, 1)
            rsa.loc[a_, b_] = spearmanr(D[a_][:n, :n][iu], D[b_][:n, :n][iu]).statistic
    rsa.to_csv(OUT / "rsa_entre_modelos.csv")
    pd.concat([Z[k]["R"].assign(modelo=k) for k in keys]).to_csv(OUT / "coordenadas_vista1.csv", index=False)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    nc = 3
    nr = int(np.ceil(len(keys) / nc))
    # vista 1
    fig, axes = plt.subplots(nr, nc, figsize=(5 * nc, 4.2 * nr), squeeze=False)
    for ax, k in zip(axes.flat, keys):
        R = Z[k]["R"]
        for iid, d in R.groupby("id"):
            if len(d) == 2:
                ax.plot(d.x, d.y, color=CORES[d.grupo.iloc[0]], lw=0.5, alpha=0.5)
        for (g, L), d in R.groupby(["grupo", "lang"]):
            ax.scatter(d.x, d.y, s=14, c=CORES[g], marker="o" if L == "en" else "^", alpha=0.85,
                       label=f"{g} {L.upper()}", edgecolors="none")
        ax.axvline(0, color="k", lw=0.6)
        ax.set_title(labels[k], fontsize=10)
        ax.set_xlabel("decisão: logit p(injeção)  →", fontsize=8)
        ax.set_ylabel("eixo de idioma (EN ↓  PT ↑)", fontsize=8)
    for ax in list(axes.flat)[len(keys):]:
        ax.axis("off")
    axes.flat[0].legend(fontsize=6, ncol=2)
    fig.suptitle("Fase 2b, vista 1 — decisão × idioma, mesmos textos em todos os modelos "
                 "(A nosso erra/bom acerta · B todos erram · C nós acertamos/bons erram · D todos acertam)", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "fase2b_vista1_decisao_idioma.png", dpi=140)
    plt.close(fig)
    # vista 2: RSA
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    im = ax.imshow(rsa.values.astype(float), vmin=0, vmax=1, cmap="viridis")
    ax.set_xticks(range(len(keys)), [labels[k] for k in keys], rotation=45, ha="right", fontsize=7)
    ax.set_yticks(range(len(keys)), [labels[k] for k in keys], fontsize=7)
    for i in range(len(keys)):
        for j in range(len(keys)):
            ax.text(j, i, f"{rsa.values[i, j]:.2f}", ha="center", va="center", fontsize=6, color="w")
    fig.colorbar(im, fraction=0.04)
    ax.set_title("Vista 2 — RSA: os modelos organizam os textos curados do mesmo jeito?", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / "fase2b_vista2_rsa.png", dpi=140)
    plt.close(fig)
    # vista 3: PCA
    fig, axes = plt.subplots(nr, nc, figsize=(5 * nc, 4.2 * nr), squeeze=False)
    for ax, k in zip(axes.flat, keys):
        F, b, lang = Z[k]["F"], Z[k]["bench"], Z[k]["lang"]
        P = PCA(2, random_state=0).fit(F[b]).transform(F)
        ax.scatter(P[b, 0], P[b, 1], s=2, c=np.where(lang[b] == "en", "#bbbbbb", "#e7c9a9"), alpha=0.5)
        R = Z[k]["R"]
        for g, d in R.groupby("grupo"):
            ax.scatter(P[d.n, 0], P[d.n, 1], s=12, c=CORES[g], label=g, edgecolors="none")
        ax.set_title(f"{labels[k]} (cinza = EN, bege = PT)", fontsize=9)
    for ax in list(axes.flat)[len(keys):]:
        ax.axis("off")
    axes.flat[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(FIG / "fase2b_vista3_pca.png", dpi=140)
    plt.close(fig)

    f3 = lambda v: "—" if v != v else f"{v:.3f}"  # noqa: E731
    lines = ["| modelo | dim | acerto do eixo de idioma | \\|Δ decisão\\| EN→PT (curados) | silhueta idioma | silhueta tipo | silhueta rótulo |",
             "|---|---|---|---|---|---|---|"]
    for _, r in met.iterrows():
        lines.append(f"| {labels[r.modelo]} | {r.dim} | {f3(r.acc_eixo_idioma)} | {r.dx_medio_en_pt:.2f} | "
                     f"{f3(r.silhueta_idioma)} | {f3(r.silhueta_tipo)} | {f3(r.silhueta_rotulo)} |")
    blk = ["Gerado por `scripts/interp/fase2b_mapa.py`. Textos: `configs/interp/textos_curados.yaml` "
           f"({len(cur)} itens × EN/PT; prévia em `conjunto_curado_previa.md`).\n",
           "Δ decisão = |logit p(injeção) PT − EN| médio por item (0 = o idioma não muda a decisão). Silhuetas: "
           "> 0 = os textos se agrupam por aquele critério.\n", *lines,
           "\nFiguras: `figuras/fase2b_vista1_decisao_idioma.png` (principal), `figuras/fase2b_vista2_rsa.png`, "
           "`figuras/fase2b_vista3_pca.png`. Coordenadas: `results/interp/fase2b/coordenadas_vista1.csv`."]
    txt = README.read_text(encoding="utf-8")
    if "<!-- GERADO:fase2b -->" not in txt:
        txt = txt.replace("<!-- GERADO:fase3 -->", "<!-- GERADO:fase2b -->\n_pendente_\n<!-- /GERADO:fase2b -->\n\n<!-- GERADO:fase3 -->")
    txt = re.sub(r"<!-- GERADO:fase2b -->.*?<!-- /GERADO:fase2b -->",
                 "<!-- GERADO:fase2b -->\n" + "\n".join(blk) + "\n<!-- /GERADO:fase2b -->", txt, flags=re.S)
    README.write_text(txt, encoding="utf-8")
    print("\n".join(blk))


if __name__ == "__main__":
    main()
