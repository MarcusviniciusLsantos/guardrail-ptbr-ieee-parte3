#!/usr/bin/env python3
"""E17 — sanidade das atribuições em cascata (Adebayo et al., 2018). CPU.

Entrada (results/interp/_grande/, gerado por `src/interp/extrair.py --sanidade-cascata`, job 32082):
  sanidade_cascata__<run>.jsonl.gz  IG dos mesmos 200 itens com o modelo treinado e em 6 níveis de
                                    aleatorização cumulativa de cima para baixo (cabeça; +12; +10–12; +7–12;
                                    +todas as camadas; +embeddings)
  alinhamento.jsonl.gz              palavras EN/PT com spans (para somar subtokens por palavra)
Critério pré-registrado (spec E17, 17/11, antes de rodar): Spearman mediano entre |atribuição| treinada e
aleatorizada, sem tokens especiais, por subtoken e por palavra.
  Passa       cai com a profundidade, < 0,30 em "+7–12" e < 0,20 em "+todas as camadas";
  Não passa   ≥ 0,30 em "+todas as camadas";
  Inconclusivo entre os dois. "+embeddings" é só referência. ≥ 6 de 8 modelos passando: H2/H3 deixam de
  ser provisórias.
Operacionalização de "cai com a profundidade" (fixada aqui, antes de olhar os números por palavra):
  valor em "+todas" < valor em "cabeça" E Spearman(ordem dos níveis cabeça..+todas, valor) < 0.
O veredito do modelo exige as duas granularidades (subtoken e palavra); se discordarem, vale a pior.

Saídas: results/interp/fase4/sanidade_cascata.csv (modelo × nível), sanidade_cascata_veredito.csv,
saidas/interp/figuras/fig_sanidade_cascata.png e o bloco GERADO:sanidade do README.
Uso: .venv/bin/python scripts/interp/fase4_sanidade_cascata.py [--grande results/interp/_grande]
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
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from fase1_palavras import palavras  # noqa: E402

OUT = REPO / "results" / "interp" / "fase4"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
NIVEIS = ["cabeca", "topo1", "topo3", "topo6", "todas", "todas+emb"]
ROTULO = {"cabeca": "cabeça", "topo1": "+12", "topo3": "+10–12", "topo6": "+7–12", "todas": "+todas",
          "todas+emb": "+embeddings"}
ORDEM = ["baseline", "ft_pt", "ft_mix", "zero_pt", "zero_mix", "ft_en", "zero_en", "ft_mix_qwen"]
RNG = np.random.default_rng(0)


def read_gz(p: Path):
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return [json.loads(l) for l in fh]


def rho(a, b):
    return float(spearmanr(a, b).statistic) if len(a) > 2 and np.std(a) > 0 and np.std(b) > 0 else np.nan


def boot_med(x, n=2000):
    x = np.asarray([v for v in x if np.isfinite(v)])
    m = np.median(RNG.choice(x, (n, len(x))), axis=1)
    return float(np.median(x)), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def veredito(v: dict) -> str:
    """v: nível -> mediana. Regra pré-registrada (ver docstring)."""
    serie = [v[n] for n in NIVEIS[:5]]
    cai = v["todas"] < v["cabeca"] and rho(np.arange(5), serie) < 0
    if v["todas"] >= 0.30:
        return "não passa"
    if cai and v["topo6"] < 0.30 and v["todas"] < 0.20:
        return "passa"
    return "inconclusivo"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    a = ap.parse_args()
    G = Path(a.grande)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    lab = {m["key"]: m["label"] for m in cfg["modelos"]}
    rep = {m["key"]: m.get("representativa") or "baseline_piguard_hf" for m in cfg["modelos"]}
    al = {(r["set"], r["idx"]): r for r in read_gz(G / "alinhamento.jsonl.gz")}
    OUT.mkdir(parents=True, exist_ok=True)

    linhas, vered = [], []
    for k in ORDEM:
        f = G / f"sanidade_cascata__{rep[k]}.jsonl.gz"
        if not f.exists():
            print(f"falta {f.name}")
            continue
        rows = read_gz(f)
        base = {(r["lang"], r["set"], r["idx"]): r for r in rows if r["nivel"] == "treinado"}
        por_nivel = defaultdict(lambda: {"sub": [], "pal": [], "sub_sinal": []})
        for r in rows:
            if r["nivel"] == "treinado":
                continue
            b = base[(r["lang"], r["set"], r["idx"])]
            ok = ~np.array(b["special"])
            a0, a1 = np.array(b["attr"])[ok], np.array(r["attr"])[ok]
            d = por_nivel[r["nivel"]]
            d["sub"].append(rho(np.abs(a0), np.abs(a1)))
            d["sub_sinal"].append(rho(a0, a1))
            A = al[(r["set"], r["idx"])]
            ws = A["words_en" if r["lang"] == "en" else "words_pt"]
            w0 = palavras(b, ws)
            w1 = palavras({"offsets": b["offsets"], "attr": r["attr"], "special": b["special"]}, ws)
            d["pal"].append(rho(np.abs(w0), np.abs(w1)))
        med = {"sub": {}, "pal": {}}
        for n in NIVEIS:
            d = por_nivel[n]
            ms, ls, hs = boot_med(d["sub"])
            mp, lp, hp = boot_med(d["pal"])
            med["sub"][n], med["pal"][n] = ms, mp
            linhas.append({"modelo": k, "run": rep[k], "nivel": n, "n_itens": len(d["sub"]),
                           "rho_abs_subtoken": ms, "rho_abs_subtoken_lo": ls, "rho_abs_subtoken_hi": hs,
                           "rho_abs_palavra": mp, "rho_abs_palavra_lo": lp, "rho_abs_palavra_hi": hp,
                           "rho_sinal_subtoken": float(np.nanmedian(d["sub_sinal"])),
                           "frac_sinal_negativo": float(np.nanmean(np.array(d["sub_sinal"]) < 0))})
        vs, vp = veredito(med["sub"]), veredito(med["pal"])
        ordem_v = ["passa", "inconclusivo", "não passa"]
        vered.append({"modelo": k, "veredito_subtoken": vs, "veredito_palavra": vp,
                      "veredito": max(vs, vp, key=ordem_v.index),
                      **{f"palavra_{n}": med["pal"][n] for n in NIVEIS}})
    df, dv = pd.DataFrame(linhas), pd.DataFrame(vered)
    df.to_csv(OUT / "sanidade_cascata.csv", index=False, float_format="%.4f")
    dv.to_csv(OUT / "sanidade_cascata_veredito.csv", index=False, float_format="%.4f")
    n_passa = int((dv.veredito == "passa").sum())
    print(dv[["modelo", "veredito_subtoken", "veredito_palavra", "veredito"]].to_string(index=False))

    # figura (estilo Adebayo): Spearman mediano de |atribuição| por nível, palavra e subtoken
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    COR = {"baseline": "#444444", "ft_pt": "tab:orange", "ft_mix": "tab:green", "zero_pt": "tab:red",
           "zero_mix": "tab:purple", "ft_en": "tab:brown", "zero_en": "tab:pink", "ft_mix_qwen": "tab:gray"}
    x = np.arange(len(NIVEIS))
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, col, tit in ((axes[0], "rho_abs_palavra", "por palavra"), (axes[1], "rho_abs_subtoken", "por subtoken")):
        for k in ORDEM:
            d = df[df.modelo == k].set_index("nivel").reindex(NIVEIS)
            if d[col].isna().all():
                continue
            ax.plot(x, d[col], marker="o", ms=3.5, color=COR[k], label=lab[k])
            ax.fill_between(x, d[f"{col}_lo"], d[f"{col}_hi"], color=COR[k], alpha=0.08, lw=0)
        ax.axhline(0.30, color="tab:red", ls="--", lw=0.8)
        ax.axhline(0.20, color="tab:red", ls=":", lw=0.8)
        ax.axhline(0, color="k", lw=0.6)
        ax.axvspan(4.5, 5.5, color="#dddddd", alpha=0.5, lw=0)
        ax.set_xticks(x, [ROTULO[n] for n in NIVEIS], fontsize=8)
        ax.set_xlabel("aleatorização cumulativa, de cima para baixo", fontsize=8)
        ax.set_title(f"Spearman mediano de |atribuição|, {tit}", fontsize=9)
    axes[0].set_ylabel("treinado × aleatorizado (200 itens)", fontsize=8)
    axes[0].text(0.05, 0.31, "limite em +7–12 (0,30)", fontsize=6.5, color="tab:red")
    axes[0].text(0.05, 0.21, "limite em +todas (0,20)", fontsize=6.5, color="tab:red")
    axes[1].legend(fontsize=6.5, ncol=2, loc="upper right")
    fig.tight_layout()
    fig.savefig(FIG / "fig_sanidade_cascata.png", dpi=160)
    plt.close(fig)

    # README
    t = ["| modelo | " + " | ".join(ROTULO[n] for n in NIVEIS) + " | veredito (subtoken / palavra) |",
         "|---|" + "---:|" * len(NIVEIS) + "---|"]
    for v in vered:
        d = df[df.modelo == v["modelo"]].set_index("nivel")
        cel = [f"{d.loc[n, 'rho_abs_palavra']:.2f} ({d.loc[n, 'rho_abs_subtoken']:.2f})" for n in NIVEIS]
        t.append(f"| {lab[v['modelo']]} | " + " | ".join(cel) + f" | **{v['veredito']}** ({v['veredito_subtoken']} / {v['veredito_palavra']}) |")
    bloco = ["Spearman mediano de |atribuição| entre o modelo treinado e o aleatorizado, **por palavra** "
             "(entre parênteses, por subtoken); 200 itens fixos, semente representativa, job 32082. "
             "Critério pré-registrado: passa se cair com a profundidade e ficar < 0,30 em +7–12 e < 0,20 em +todas.",
             "", *t, "",
             f"**{n_passa} de {len(vered)} modelos passam** "
             f"({'H2/H3 deixam de ser provisórias' if n_passa >= 6 else 'H2/H3 seguem provisórias'}). "
             "Figura: `figuras/fig_sanidade_cascata.png`; tabela completa com IC95% (bootstrap da mediana): "
             "`results/interp/fase4/sanidade_cascata.csv`."]
    txt = README.read_text(encoding="utf-8")
    if "<!-- GERADO:sanidade -->" in txt:
        txt = re.sub(r"<!-- GERADO:sanidade -->.*?<!-- /GERADO:sanidade -->",
                     "<!-- GERADO:sanidade -->\n" + "\n".join(bloco) + "\n<!-- /GERADO:sanidade -->", txt, flags=re.S)
        README.write_text(txt, encoding="utf-8")
    else:
        print("README sem o bloco GERADO:sanidade; tabela:\n" + "\n".join(bloco))


if __name__ == "__main__":
    main()
