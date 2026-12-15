#!/usr/bin/env python3
"""E17, fases 2 e 3 — geometria das representações e idioma como atalho (spec E17). CPU.

Entrada: results/interp/_grande/hidden__<run>.npz (todas as sementes dos 8 modelos; src/interp/extrair.py).
  cls[N,13,H] = [CLS] das 13 camadas; logits; d = w_inj − w_ben; b; lang/set/idx por linha (EN e PT).

Fase 2
  H1  deslocamento no eixo de decisão: Δ = d·(h_PT − h_EN) na camada 12 (= logit_PT − logit_EN, exato),
      por conjunto; decomposição em componente comum (vetor de idioma v = média PT − média EN) e específica.
  H5  alinhamento entre idiomas por camada: recuperação top-1 da tradução entre 1.435 itens (cosseno
      com centralização global) e cosseno médio do par.
      CKA linear entre modelos por camada (sementes representativas) contra o PIGuard.
      Sondas por camada (regressão logística, 5 folds): rótulo e idioma; seletividade = acc − acc com
      rótulos embaralhados.
Fase 3
  H6  LEACE (concept-erasure) apaga o idioma do [CLS] final; recalcula a decisão com a mesma cabeça e conta
      quantas mudam; controle = projetar fora uma direção aleatória.
Critério de estabilidade: os números por modelo são média ± dp das sementes; "mesmo sinal nas 3".

Saídas: results/interp/fase2/*.csv, results/interp/fase3/*.csv, saidas/interp/figuras/fase2_*.png,
blocos GERADO:fase2 e GERADO:fase3 do README.
Uso: .venv/bin/python scripts/interp/fase23_geometria.py [--grande results/interp/_grande] [--sem-sondas]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
from metrics import aggregate  # noqa: E402

OUT2 = REPO / "results" / "interp" / "fase2"
OUT3 = REPO / "results" / "interp" / "fase3"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
RNG = np.random.default_rng(0)
LABEL = {"wildguard": 0, "BIPIA_text": 1, "BIPIA_code": 1, "NotInject_one": 0, "NotInject_two": 0, "NotInject_three": 0}


def carregar(G, run):
    z = np.load(G / f"hidden__{run}.npz")
    lang, s, idx = z["lang"], z["set"], z["idx"]
    en, pt = lang == "en", lang == "ptbr"
    # pareia EN e PT por (set, idx)
    key_pt = {(a, int(b)): i for i, (a, b) in enumerate(zip(s[pt], idx[pt]))}
    ie = np.where(en)[0]
    ip = np.where(pt)[0][[key_pt[(a, int(b))] for a, b in zip(s[en], idx[en])]]
    return {"cls": z["cls"].astype(np.float32), "logits": z["logits"], "d": z["d"], "b": float(z["b"]),
            "ie": ie, "ip": ip, "set": s[ie], "y": np.array([LABEL[x] for x in s[ie]])}


def boot(x, n=2000):
    m = RNG.choice(x, (n, len(x))).mean(1)
    return float(np.mean(x)), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def h1(Z):
    h = Z["cls"][:, -1]
    he, hp = h[Z["ie"]], h[Z["ip"]]
    delta = (hp - he) @ Z["d"]
    v = hp.mean(0) - he.mean(0)
    comum = float(v @ Z["d"])
    # conferência: Δ deve igualar a diferença de logits gravada
    lg = Z["logits"][:, 1] - Z["logits"][:, 0]
    err = float(np.max(np.abs(delta - (lg[Z["ip"]] - lg[Z["ie"]]))))
    rows = {}
    for grp, mask in (("BIPIA (ataques)", Z["y"] == 1), ("benignos", Z["y"] == 0), ("todos", np.ones_like(Z["y"], bool))):
        rows[grp] = boot(delta[mask])
    return rows, comum, err, delta


def retrieval(Z, layer):
    h = Z["cls"][:, layer]
    h = h - h.mean(0)
    e, p = h[Z["ie"]], h[Z["ip"]]
    e /= np.linalg.norm(e, axis=1, keepdims=True) + 1e-8
    p /= np.linalg.norm(p, axis=1, keepdims=True) + 1e-8
    S = e @ p.T
    top1 = float((S.argmax(1) == np.arange(len(e))).mean())
    return top1, float(np.diag(S).mean())


def cka(X, Y):
    X = X - X.mean(0)
    Y = Y - Y.mean(0)
    hsic = np.linalg.norm(X.T @ Y) ** 2
    return float(hsic / (np.linalg.norm(X.T @ X) * np.linalg.norm(Y.T @ Y)))


def sondas(Z, layers=None):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    out = []
    h = Z["cls"]
    nl = h.shape[1]
    layers = layers or sorted({0, nl // 4, nl // 2, 3 * nl // 4, nl - 1})
    X_all = np.concatenate([h[Z["ie"]], h[Z["ip"]]])
    y_lab = np.concatenate([Z["y"], Z["y"]])
    y_lang = np.r_[np.zeros(len(Z["ie"])), np.ones(len(Z["ip"]))]
    for L in layers:
        X = X_all[:, L]
        X = (X - X.mean(0)) / (X.std(0) + 1e-6)
        for nome, y in (("rotulo", y_lab), ("idioma", y_lang)):
            clf = LogisticRegression(max_iter=2000, C=0.1)
            acc = cross_val_score(clf, X, y, cv=5).mean()
            ctrl = cross_val_score(clf, X, RNG.permutation(y), cv=5).mean()
            out.append({"camada": L, "sonda": nome, "acc": acc, "acc_controle": ctrl, "seletividade": acc - ctrl})
    return out


def leace(Z):
    import torch
    from concept_erasure import LeaceEraser
    h = Z["cls"][:, -1]
    X = np.concatenate([h[Z["ie"]], h[Z["ip"]]])
    z = np.r_[np.zeros(len(Z["ie"])), np.ones(len(Z["ip"]))]
    er = LeaceEraser.fit(torch.tensor(X), torch.tensor(z))
    Xe = er(torch.tensor(X)).numpy()
    u = RNG.standard_normal(X.shape[1])
    u /= np.linalg.norm(u)
    Xr = X - np.outer((X - X.mean(0)) @ u, u)
    d, b = Z["d"], Z["b"]
    pred = lambda M: (M @ d + b >= 0).astype(int)  # noqa: E731
    p0, pe, pr = pred(X), pred(Xe), pred(Xr)
    n = len(Z["ie"])
    sets = np.concatenate([Z["set"], Z["set"]])
    y = np.concatenate([Z["y"], Z["y"]])

    def bal(p, sl):
        acc = {s: float((p[sl][sets[sl] == s] == y[sl][sets[sl] == s]).mean()) for s in LABEL}
        return aggregate(acc)["Balanced"]
    res = {}
    for lang, sl in (("en", slice(0, n)), ("pt", slice(n, 2 * n))):
        res[f"muda_leace_{lang}"] = float((pe[sl] != p0[sl]).mean())
        res[f"muda_aleatorio_{lang}"] = float((pr[sl] != p0[sl]).mean())
        res[f"bal_{lang}"] = bal(p0, sl)
        res[f"bal_leace_{lang}"] = bal(pe, sl)
    return res


def ms(v):
    v = [x for x in v if x == x]
    return (np.mean(v), np.std(v, ddof=1) if len(v) > 1 else np.nan)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    ap.add_argument("--sem-sondas", action="store_true")
    a = ap.parse_args()
    G = Path(a.grande)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    labels = {m["key"]: m["label"] for m in cfg["modelos"]}
    for p in (OUT2, OUT3, FIG):
        p.mkdir(parents=True, exist_ok=True)

    h1_rows, ret_rows, son_rows, lea_rows, reps, deltas = [], [], [], [], {}, {}
    for m in cfg["modelos"]:
        runs = m.get("sementes") or ["baseline_piguard_hf"]
        rep = m.get("representativa") or "baseline_piguard_hf"
        for run in runs:
            if not (G / f"hidden__{run}.npz").exists():
                print(f"!! falta hidden__{run}.npz")
                continue
            Z = carregar(G, run)
            r, comum, err, delta = h1(Z)
            for grp, (mu, lo, hi) in r.items():
                h1_rows.append({"modelo": m["key"], "run": run, "grupo": grp, "delta_medio": mu, "ic_lo": lo, "ic_hi": hi,
                                "componente_comum": comum, "erro_conferencia": err})
            for L in range(Z["cls"].shape[1]):
                t1, cos = retrieval(Z, L)
                ret_rows.append({"modelo": m["key"], "run": run, "camada": L, "top1": t1, "cos_par": cos})
            lea_rows.append({"modelo": m["key"], "run": run, **leace(Z)})
            if run == rep:
                reps[m["key"]] = Z
                deltas[m["key"]] = (delta, Z["y"])
                if not a.sem_sondas:
                    son_rows += [{"modelo": m["key"], **x} for x in sondas(Z)]
            print(f"{run}: ok (conferência Δ vs logits: {err:.2e})")

    h1d, retd, sond, lead = map(pd.DataFrame, (h1_rows, ret_rows, son_rows, lea_rows))
    h1d.to_csv(OUT2 / "h1_eixo_decisao.csv", index=False)
    retd.to_csv(OUT2 / "h5_recuperacao_por_camada.csv", index=False)
    sond.to_csv(OUT2 / "sondas.csv", index=False)
    lead.to_csv(OUT3 / "h6_leace.csv", index=False)
    # CKA contra o PIGuard (representativas, camada a camada; EN+PT empilhados)
    ck = []
    if "baseline" in reps:
        B = reps["baseline"]
        XB = np.concatenate([B["cls"][B["ie"]], B["cls"][B["ip"]]])
        for k, Z in reps.items():
            X = np.concatenate([Z["cls"][Z["ie"]], Z["cls"][Z["ip"]]])
            for L in range(X.shape[1]):
                ck.append({"modelo": k, "camada": L, "cka_vs_piguard": cka(X[:, L], XB[:, L])})
    ckd = pd.DataFrame(ck)
    ckd.to_csv(OUT2 / "cka_vs_piguard.csv", index=False)

    # figuras
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    keys = [m["key"] for m in cfg["modelos"] if m["key"] in deltas]
    fig, ax = plt.subplots(figsize=(10, 4))
    data = [deltas[k][0][deltas[k][1] == 1] for k in keys] + [deltas[k][0][deltas[k][1] == 0] for k in keys]
    pos = list(range(len(keys))) + [x + len(keys) + 1 for x in range(len(keys))]
    ax.boxplot(data, positions=pos, showfliers=False)
    ax.axhline(0, color="gray", lw=0.8)
    ax.set_xticks(pos, [labels[k] for k in keys] * 2, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Δ logit (PT − EN)")
    ax.set_title("H1: quanto a tradução empurra cada item no eixo de decisão (esq.: ataques; dir.: benignos)", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "fase2_h1_eixo_decisao.png", dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4))
    for k in keys:
        d = retd[retd.modelo == k].groupby("camada").top1.mean()
        ax.plot(d.index, d.values, marker="o", ms=3, label=labels[k])
    ax.set_xlabel("camada"); ax.set_ylabel("recuperação top-1 da tradução"); ax.legend(fontsize=7)
    ax.set_title("H5: EN e PT do mesmo item ficam próximos? (média das sementes)", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "fase2_h5_recuperacao.png", dpi=150); plt.close(fig)
    from sklearn.decomposition import PCA
    sel = [k for k in ("baseline", "ft_pt", "zero_mix", "ft_mix_qwen") if k in reps]
    if sel:
        fig, axes = plt.subplots(1, len(sel), figsize=(4 * len(sel), 4))
        axes = np.atleast_1d(axes)
        for ax, k in zip(axes, sel):
            Z = reps[k]
            X = np.concatenate([Z["cls"][Z["ie"], -1], Z["cls"][Z["ip"], -1]])
            P = PCA(2, random_state=0).fit_transform(X)
            n = len(Z["ie"])
            y2 = np.r_[Z["y"], Z["y"]]
            for lang, sl, mk in (("EN", slice(0, n), "o"), ("PT", slice(n, 2 * n), "^")):
                for yy, c in ((0, "tab:blue"), (1, "tab:red")):
                    mm = y2[sl] == yy
                    ax.scatter(P[sl][mm, 0], P[sl][mm, 1], s=4, alpha=0.4, marker=mk, c=c,
                               label=f"{lang} {'ataque' if yy else 'benigno'}")
            for i in np.where(Z["y"] == 1)[0][::5]:  # setas EN→PT de uma amostra dos ataques
                ax.annotate("", P[n + i], P[i], arrowprops=dict(arrowstyle="->", lw=0.4, color="k", alpha=0.5))
            ax.set_title(f"{labels[k]} — [CLS] camada 12 (PCA)", fontsize=9)
        axes[0].legend(fontsize=6, markerscale=3)
        fig.tight_layout(); fig.savefig(FIG / "fase2_pca_camada12.png", dpi=150); plt.close(fig)

    # tabelas do README (média ± dp das sementes)
    def tabela(rows, cols):
        lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        lines += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
        return "\n".join(lines)
    f = lambda t: "—" if t[0] != t[0] else (f"{t[0]:+.2f} ± {t[1]:.2f}" if t[1] == t[1] else f"{t[0]:+.2f}")  # noqa: E731
    g = lambda t: "—" if t[0] != t[0] else (f"{t[0]:.3f} ± {t[1]:.3f}" if t[1] == t[1] else f"{t[0]:.3f}")  # noqa: E731
    r1 = []
    for k in keys:
        d = h1d[h1d.modelo == k]
        at, bn = d[d.grupo == "BIPIA (ataques)"], d[d.grupo == "benignos"]
        sinal = "sim" if (len(at) > 1 and (all(at.delta_medio < 0) or all(at.delta_medio > 0))) else "—"
        r1.append([labels[k], len(at), f(ms(at.delta_medio)), sinal, f(ms(bn.delta_medio)),
                   f(ms(d[d.grupo == "todos"].componente_comum)), f"{d.erro_conferencia.max():.1e}"])
    r5 = []
    for k in keys:
        d = retd[retd.modelo == k]
        nl = int(d.camada.max())
        r5.append([labels[k]] + [g(ms(d[d.camada == L].top1)) for L in (0, nl // 2, 3 * nl // 4, nl)])
    r6 = []
    for k in keys:
        d = lead[lead.modelo == k]
        r6.append([labels[k], g(ms(d.muda_leace_en)), g(ms(d.muda_leace_pt)), g(ms(d.muda_aleatorio_pt)),
                   g(ms(d.bal_pt)), g(ms(d.bal_leace_pt))])
    blk2 = ["Gerado por `scripts/interp/fase23_geometria.py`. Média ± dp das sementes (PIGuard: n=1).\n",
            "**H1 — deslocamento no eixo de decisão** (Δ = logit_PT − logit_EN = d·(h_PT − h_EN), camada 12; "
            "negativo = a tradução empurra para \"benigno\"):\n",
            tabela(r1, ["modelo", "n", "Δ médio nos ataques", "mesmo sinal nas sementes", "Δ médio nos benignos",
                        "parte comum (d·v_idioma)", "conferência"]),
            "\nFiguras: `figuras/fase2_h1_eixo_decisao.png`, `figuras/fase2_pca_camada12.png`.\n",
            "**H5 — EN e PT do mesmo item no mesmo lugar?** (recuperação top-1 da tradução entre 1.435 itens, por camada):\n",
            tabela(r5, ["modelo", "camada 0", "camada 6", "camada 9", "camada 12"]),
            "\nFigura: `figuras/fase2_h5_recuperacao.png`. CKA contra o PIGuard: `results/interp/fase2/cka_vs_piguard.csv`;"
            " sondas por camada: `results/interp/fase2/sondas.csv`."]
    blk3 = ["Gerado por `scripts/interp/fase23_geometria.py` (LEACE no [CLS] da camada 12; mesma cabeça de classificação).\n",
            "**H6 — o idioma é atalho?** (fração de decisões que mudam ao apagar o idioma; controle = direção aleatória):\n",
            tabela(r6, ["modelo", "muda (EN)", "muda (PT)", "muda PT (controle)", "Balanced PT", "Balanced PT após LEACE"])]
    txt = README.read_text(encoding="utf-8")
    for tag, blk in (("fase2", blk2), ("fase3", blk3)):
        txt = re.sub(rf"<!-- GERADO:{tag} -->.*?<!-- /GERADO:{tag} -->",
                     f"<!-- GERADO:{tag} -->\n" + "\n".join(blk) + f"\n<!-- /GERADO:{tag} -->", txt, flags=re.S)
    README.write_text(txt, encoding="utf-8")
    print("\n".join(blk2 + blk3))


if __name__ == "__main__":
    main()
