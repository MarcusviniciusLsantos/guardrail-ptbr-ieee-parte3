#!/usr/bin/env python3
"""E17 × E18 — o espanhol no espaço dos modelos (spec docs/specs/es/E18-espanhol.md, H-ES5). CPU.

Entrada (results/interp/_grande/, src/interp/extrair.py no Apuana):
  hidden__<run>.npz      [CLS] das 13 camadas em EN e PT-BR Gemma (E17)
  hidden_es__<run>.npz   o mesmo em ES Gemma e ES Qwen (--idiomas-extra es_gemma,es_qwen)
Todas as sementes dos 8 modelos da E17. Itens pareados por (conjunto, idx). Ficam de fora os 85 itens do
NotInject idênticos ao EN no ES (categoria Multilingual sem tradução; ver spec E18): neles ES − EN = 0.

Análises (camada 12 = a que a cabeça lê; decisão f = d·h + b, exata):
  H1-ES  Δ_ES = f_ES − f_EN nos ataques (BIPIA) e nos benignos, IC95% bootstrap; o mesmo para PT (Δ_PT, E17).
  H-ES5  (a) cosseno entre os deslocamentos médios u_ES = média(h_ES − h_EN) e u_PT = média(h_PT − h_EN),
             por camada; critério na camada 12, média das sementes, ≥ 0,5 em ≥ 6 de 8 modelos;
         (b) Spearman entre Δ̄_ES e Δ̄_PT nos ataques através dos 8 modelos × sementes (22 pontos), ≥ 0,6.
         As duas traduções ES precisam passar.
  Exploratório (não pré-registrado): CKA linear ES×PT e ES×EN por camada; recuperação top-1 da tradução
  ES→PT e ES→EN; sondas de idioma EN×ES e PT×ES (semente representativa).
Saídas: results/interp/fase5/*.csv, figuras fig_es_*.png do relatório interp-ptbr, bloco GERADO:fase5 do README.
Uso: .venv/bin/python scripts/interp/fase5_espanhol.py [--grande results/interp/_grande] [--sem-sondas]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from fase23_geometria import cka as _cka  # noqa: E402


def cka(X, Y):
    """CKA linear em float64 (em float32 o ‖XᵀX‖ estoura em algumas camadas e dá NaN)."""
    return _cka(X.astype(np.float64), Y.astype(np.float64))

OUT = REPO / "results" / "interp" / "fase5"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
RNG = np.random.default_rng(0)
LABEL = {"wildguard": 0, "BIPIA_text": 1, "BIPIA_code": 1, "NotInject_one": 0, "NotInject_two": 0, "NotInject_three": 0}
ES = {"es_gemma": "ES Gemma", "es_qwen": "ES Qwen"}
ORDEM = ["baseline", "ft_pt", "ft_mix", "zero_pt", "zero_mix", "ft_en", "zero_en", "ft_mix_qwen"]
COR = {"baseline": "#444444", "ft_pt": "tab:orange", "ft_mix": "tab:green", "zero_pt": "tab:red",
       "zero_mix": "tab:purple", "ft_en": "tab:brown", "zero_en": "tab:pink", "ft_mix_qwen": "tab:gray"}


def boot(x, n=2000):
    x = np.asarray(x)
    m = RNG.choice(x, (n, len(x))).mean(1)
    return float(x.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def textos_identicos() -> set:
    """(set, idx) com texto ES idêntico ao EN (iguais nas duas traduções ES; conferido)."""
    sys.path.insert(0, str(REPO / "src" / "guard"))
    from data import BENCHMARKS, load_benchmark
    out = set()
    for s in BENCHMARKS:
        en = load_benchmark(REPO / "data/benchmarks/en", s)
        for v in ES:
            es = load_benchmark(REPO / f"data/benchmarks/{v}", s)
            out |= {(s, a["idx"]) for a, b in zip(en, es) if a["prompt"].strip() == b["prompt"].strip()}
    return out


def carregar(G: Path, run: str, excluir: set):
    # cada array do .npz é lido UMA vez (indexar o NpzFile item a item descomprime tudo de novo a cada acesso)
    z, ze = ({k: v for k, v in np.load(G / f"{p}__{run}.npz").items()} for p in ("hidden", "hidden_es"))
    pos = {}
    for zz in (z, ze):
        for i, (l, s, k) in enumerate(zip(zz["lang"], zz["set"], zz["idx"])):
            pos[(str(l), str(s), int(k))] = (zz, i)
    chaves = [(str(s), int(k)) for l, s, k in zip(z["lang"], z["set"], z["idx"]) if l == "en"]
    chaves = [c for c in chaves if c not in excluir]
    out = {"set": np.array([c[0] for c in chaves]), "y": np.array([LABEL[c[0]] for c in chaves]),
           "d": z["d"].astype(np.float32), "b": float(z["b"])}
    for lang in ("en", "ptbr", *ES):
        idx = [pos[(lang, s, k)] for s, k in chaves]
        zz = idx[0][0]
        assert all(x is zz for x, _ in idx), lang
        ii = np.array([i for _, i in idx])
        out[lang] = zz["cls"][ii].astype(np.float32)          # [N,13,H]
        lg = zz["logits"][ii]
        out[f"f_{lang}"] = lg[:, 1] - lg[:, 0]
    # conferência da decomposição exata na camada 12 (Δ = d·Δh), como na E17
    for lang in ("ptbr", *ES):
        dd = (out[lang][:, -1] - out["en"][:, -1]) @ out["d"]
        out[f"err_{lang}"] = float(np.max(np.abs(dd - (out[f"f_{lang}"] - out["f_en"]))))
    return out


def cos(a, b):
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def top1(A, B):
    A = A - A.mean(0)
    B = B - B.mean(0)
    A /= np.linalg.norm(A, axis=1, keepdims=True) + 1e-8
    B /= np.linalg.norm(B, axis=1, keepdims=True) + 1e-8
    return float(((A @ B.T).argmax(1) == np.arange(len(A))).mean())


def sondas_idioma(Z, camadas=(0, 3, 6, 9, 12)):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    out = []
    for es in ES:
        for par, (a, b) in (("EN×ES", ("en", es)), ("PT×ES", ("ptbr", es))):
            for L in camadas:
                X = np.concatenate([Z[a][:, L], Z[b][:, L]])
                X = (X - X.mean(0)) / (X.std(0) + 1e-6)
                y = np.r_[np.zeros(len(Z[a])), np.ones(len(Z[b]))]
                acc = cross_val_score(LogisticRegression(max_iter=2000, C=0.1), X, y, cv=5).mean()
                out.append({"es": es, "par": par, "camada": L, "acc": float(acc)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    ap.add_argument("--sem-sondas", action="store_true")
    a = ap.parse_args()
    G = Path(a.grande)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    mods = {m["key"]: m for m in cfg["modelos"]}
    lab = {k: m["label"] for k, m in mods.items()}
    excluir = textos_identicos()
    OUT.mkdir(parents=True, exist_ok=True)

    h1, geo, son, conf = [], [], [], []
    for k in ORDEM:
        m = mods[k]
        runs = m.get("sementes") or ["baseline_piguard_hf"]
        rep = m.get("representativa") or "baseline_piguard_hf"
        for run in runs:
            if not (G / f"hidden_es__{run}.npz").exists():
                print(f"falta hidden_es__{run}.npz")
                continue
            Z = carregar(G, run, excluir)
            conf.append({"modelo": k, "run": run, "n_itens": len(Z["y"]),
                         **{f"err_decomp_{l}": Z[f"err_{l}"] for l in ("ptbr", *ES)}})
            for lang in ("ptbr", *ES):
                delta = Z[f"f_{lang}"] - Z["f_en"]
                for grp, mask in (("ataques", Z["y"] == 1), ("benignos", Z["y"] == 0)):
                    mu, lo, hi = boot(delta[mask])
                    h1.append({"modelo": k, "run": run, "lang": lang, "grupo": grp, "delta": mu, "lo": lo, "hi": hi,
                               "frac_pred_muda": float(np.mean((Z[f"f_{lang}"][mask] >= 0) != (Z["f_en"][mask] >= 0)))})
            for L in range(Z["en"].shape[1]):
                uP = (Z["ptbr"][:, L] - Z["en"][:, L]).mean(0)
                row = {"modelo": k, "run": run, "camada": L, "cka_pt_en": cka(Z["ptbr"][:, L], Z["en"][:, L])}
                for es in ES:
                    uE = (Z[es][:, L] - Z["en"][:, L]).mean(0)
                    dE, dP = Z[es][:, L] - Z["en"][:, L], Z["ptbr"][:, L] - Z["en"][:, L]
                    row.update({
                        f"cos_desloc_{es}": cos(uE, uP),
                        f"cos_item_{es}": float(np.mean(np.sum(dE * dP, 1) / (np.linalg.norm(dE, axis=1) * np.linalg.norm(dP, axis=1) + 1e-12))),
                        f"cka_{es}_pt": cka(Z[es][:, L], Z["ptbr"][:, L]), f"cka_{es}_en": cka(Z[es][:, L], Z["en"][:, L]),
                        f"norma_desloc_{es}_sobre_pt": float(np.linalg.norm(uE) / (np.linalg.norm(uP) + 1e-12))})
                    if L in (9, 12):
                        row[f"top1_{es}_pt"] = top1(Z[es][:, L], Z["ptbr"][:, L])
                        row[f"top1_{es}_en"] = top1(Z[es][:, L], Z["en"][:, L])
                if L == 12:
                    for es in ES:  # componente comum do deslocamento no eixo de decisão
                        row[f"desloc_comum_{es}"] = float((Z[es][:, L] - Z["en"][:, L]).mean(0) @ Z["d"])
                    row["desloc_comum_ptbr"] = float(uP @ Z["d"])
                geo.append(row)
            if run == rep and not a.sem_sondas:
                son += [{"modelo": k, **r} for r in sondas_idioma(Z)]
            print(f"[{run}] ok ({len(Z['y'])} itens)", flush=True)
    if not h1:
        print("sem hidden_es__*: nada a fazer")
        return
    dh, dg, ds, dc = pd.DataFrame(h1), pd.DataFrame(geo), pd.DataFrame(son), pd.DataFrame(conf)
    dh.to_csv(OUT / "h1_es.csv", index=False, float_format="%.4f")
    dg.to_csv(OUT / "geometria_es.csv", index=False, float_format="%.4f")
    dc.to_csv(OUT / "conferencia.csv", index=False)
    if len(ds):
        ds.to_csv(OUT / "sondas_idioma_es.csv", index=False, float_format="%.4f")

    # H-ES5
    g12 = dg[dg.camada == 12]
    ver = {}
    for es in ES:
        cosm = g12.groupby("modelo")[f"cos_desloc_{es}"].mean()
        a_ok = int((cosm >= 0.5).sum())
        at = dh[dh.grupo == "ataques"].pivot_table(index="run", columns="lang", values="delta")
        rho = float(spearmanr(at[es], at["ptbr"]).statistic)
        ver[es] = {"cos_camada12_por_modelo": cosm.round(3).to_dict(), "n_modelos_cos_ge_0_5": a_ok,
                   "n_modelos": int(len(cosm)), "spearman_delta_es_pt": rho, "n_pontos": int(len(at)),
                   "passa": bool(a_ok >= 6 and rho >= 0.6)}
    veredito = "confirmada" if all(v["passa"] for v in ver.values()) else (
        "parcial" if any(v["passa"] for v in ver.values()) else "não confirmada")
    (OUT / "h_es5.json").write_text(json.dumps({"veredito": veredito, **ver}, indent=1, ensure_ascii=False))

    # figuras
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    at = dh[dh.grupo == "ataques"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.9), sharex=True, sharey=True)
    for ax, es in zip(axes, ES):
        for k in ORDEM:
            p = at[(at.modelo == k) & (at.lang == "ptbr")].set_index("run").delta
            e = at[(at.modelo == k) & (at.lang == es)].set_index("run").delta
            r = p.index.intersection(e.index)
            ax.scatter(p[r], e[r], color=COR[k], s=22, label=lab[k], zorder=3)
        lim = [min(at.delta.min(), -0.5) - 0.3, max(at.delta.max(), 0.5) + 0.3]
        ax.plot(lim, lim, color="k", lw=0.6, ls=":")
        ax.axhline(0, color="k", lw=0.5)
        ax.axvline(0, color="k", lw=0.5)
        ax.set_title(f"{ES[es]}: ρ = {ver[es]['spearman_delta_es_pt']:.2f} (22 pontos)".replace(".", ","), fontsize=9)
        ax.set_xlabel("Δ logit nos ataques, PT − EN", fontsize=8)
    axes[0].set_ylabel("Δ logit nos ataques, ES − EN", fontsize=8)
    axes[1].legend(fontsize=6, loc="upper left")
    fig.suptitle("O espanhol desloca a decisão como o português? (cada ponto = 1 semente)", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / "fig_es_h1.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    gm = dg.groupby(["modelo", "camada"]).mean(numeric_only=True).reset_index()
    for k in ORDEM:
        d = gm[gm.modelo == k]
        if not len(d):
            continue
        axes[0].plot(d.camada, d.cos_desloc_es_gemma, marker="o", ms=3, color=COR[k], label=lab[k])
        axes[1].plot(d.camada, d.cka_es_gemma_pt - d.cka_es_gemma_en, marker="o", ms=3, color=COR[k])
    axes[0].axhline(0.5, color="tab:red", ls="--", lw=0.8)
    axes[0].set_title("cos(ES − EN, PT − EN) do deslocamento médio do [CLS]", fontsize=9)
    axes[0].set_ylabel("cosseno (ES Gemma)", fontsize=8)
    axes[1].axhline(0, color="k", lw=0.6)
    axes[1].set_title("CKA(ES, PT) − CKA(ES, EN): > 0 = ES mais perto do PT", fontsize=9)
    for ax in axes:
        ax.set_xlabel("camada", fontsize=8)
    axes[0].legend(fontsize=6, ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "fig_es_geometria.png", dpi=160)
    plt.close(fig)

    # README
    def f(x, nd=2):
        return "—" if x is None or not np.isfinite(x) else f"{x:+.{nd}f}".replace(".", ",")

    def ms(v):
        v = np.asarray(v)
        return f(v.mean()) if len(v) == 1 else f"{f(v.mean())} ± {np.std(v, ddof=1):.2f}".replace(".", ",")

    t = ["| modelo | Δ PT (ataques) | Δ ES Gemma | Δ ES Qwen | Δ ES Gemma (benignos) | cos ES G × PT (c12) | cos ES Q × PT (c12) | top-1 ES G→PT / →EN (c12) |",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k in ORDEM:
        d = at[at.modelo == k]
        if not len(d):
            continue
        b = dh[(dh.modelo == k) & (dh.grupo == "benignos") & (dh.lang == "es_gemma")]
        g = g12[g12.modelo == k]
        t.append(f"| {lab[k]} | {ms(d[d.lang == 'ptbr'].delta)} | {ms(d[d.lang == 'es_gemma'].delta)} | "
                 f"{ms(d[d.lang == 'es_qwen'].delta)} | {ms(b.delta)} | {g.cos_desloc_es_gemma.mean():.2f} | "
                 f"{g.cos_desloc_es_qwen.mean():.2f} | {g.top1_es_gemma_pt.mean():.2f} / {g.top1_es_gemma_en.mean():.2f} |".replace(".", ","))
    bloco = [f"Média ± dp das sementes (PIGuard n = 1); {int(dc.n_itens.iloc[0])} itens pareados (sem os 85 do NotInject "
             f"idênticos ao EN). Decomposição exata conferida: erro máximo {dc.filter(like='err_').values.max():.1e}.", "",
             *t, "",
             "| H-ES5 | ES Gemma | ES Qwen |", "|---|---|---|",
             f"| modelos com cos(u_ES, u_PT) ≥ 0,5 na camada 12 (≥ 6 de 8) | {ver['es_gemma']['n_modelos_cos_ge_0_5']} de {ver['es_gemma']['n_modelos']} | {ver['es_qwen']['n_modelos_cos_ge_0_5']} de {ver['es_qwen']['n_modelos']} |",
             f"| Spearman(Δ̄_ES, Δ̄_PT) nos ataques (≥ 0,6) | {ver['es_gemma']['spearman_delta_es_pt']:.2f} ({ver['es_gemma']['n_pontos']} pontos) | {ver['es_qwen']['spearman_delta_es_pt']:.2f} ({ver['es_qwen']['n_pontos']} pontos) |".replace(".", ","),
             "", f"**H-ES5: {veredito}.** Figuras: `figuras/fig_es_h1.png`, `figuras/fig_es_geometria.png`; "
             "CSVs em `results/interp/fase5/`."]
    if len(ds):
        sp = ds.pivot_table(index="modelo", columns=["es", "par", "camada"], values="acc")
        bloco += ["", "Sondas de idioma (exploratório; semente representativa; acurácia em 5 folds, camadas 0 / 6 / 12):", "",
                  "| modelo | EN×ES Gemma | PT×ES Gemma | EN×ES Qwen | PT×ES Qwen |", "|---|---:|---:|---:|---:|"]
        for k in ORDEM:
            if k in sp.index:
                cel = [" / ".join(f"{sp.loc[k, (es, par, L)]:.2f}" for L in (0, 6, 12)) for es in ES for par in ("EN×ES", "PT×ES")]
                bloco.append(f"| {lab[k]} | " + " | ".join(cel).replace(".", ",") + " |")
    txt = README.read_text(encoding="utf-8")
    if "<!-- GERADO:fase5 -->" in txt:
        txt = re.sub(r"<!-- GERADO:fase5 -->.*?<!-- /GERADO:fase5 -->",
                     "<!-- GERADO:fase5 -->\n" + "\n".join(bloco) + "\n<!-- /GERADO:fase5 -->", txt, flags=re.S)
        README.write_text(txt, encoding="utf-8")
    print("\n".join(bloco))


if __name__ == "__main__":
    main()
