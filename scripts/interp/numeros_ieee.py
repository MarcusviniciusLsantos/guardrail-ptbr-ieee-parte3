#!/usr/bin/env python3
"""Números e figuras da seção de interpretabilidade do relatório IEEE.

Os números do relatório não são digitados à mão: este script lê os CSVs/JSONs gerados pelas análises
das linhas interp-ptbr (E17), es (E18) e deberta-base (E19) e escreve
  saidas/relatorio/numeros_interp.tex   macros \\interp{chave} (gerado; não editar)
  saidas/relatorio/interp_*.png          cópias das figuras usadas na seção
Uso: .venv/bin/python scripts/interp/numeros_ieee.py      (ou `make interp-numeros`)
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
R = REPO / "results" / "interp"
DEST = REPO / "saidas" / "relatorio"
FIG = REPO / "saidas"
FIGURAS = {  # destino: origem
    "interp_h1_sementes.png": FIG / "interp/figuras/fig_h1_sementes.png",
    "interp_palavras.png": FIG / "interp/figuras/fig_palavras_exemplo.png",
    "interp_espanhol.png": FIG / "interp/figuras/fig_es_h1.png",
}


def br(x, nd=2, sinal=False):
    s = f"{x:+.{nd}f}" if sinal else f"{x:.{nd}f}"
    return s.replace(".", ",").replace("-", "$-$").replace("+", "$+$")


def main():
    M = {}
    # ---------------- E17: H1 (eixo de decisão), sondas, LEACE, gatilhos, sanidade
    h1 = pd.read_csv(R / "fase2/h1_eixo_decisao.csv")
    at = h1[h1.grupo == "BIPIA (ataques)"]
    pig = at[at.modelo == "baseline"].iloc[0]
    M["h1PIGuard"], M["h1PIGuardLo"], M["h1PIGuardHi"] = br(pig.delta_medio, sinal=True), br(pig.ic_lo, sinal=True), br(pig.ic_hi, sinal=True)
    g = at.groupby("modelo").delta_medio
    M["h1FTENmedia"] = br(g.mean()["ft_en"], sinal=True)
    M["h1FTENmin"], M["h1FTENmax"] = br(g.min()["ft_en"], sinal=True), br(g.max()["ft_en"], sinal=True)
    M["h1ZeroMixMaxAbs"] = br(at[at.modelo == "zero_mix"].delta_medio.abs().max())
    com_pt = ["ft_pt", "ft_mix", "zero_pt", "zero_mix", "ft_mix_qwen"]
    M["h1ComPTmin"], M["h1ComPTmax"] = br(g.mean()[com_pt].min(), sinal=True), br(g.mean()[com_pt].max(), sinal=True)
    e = h1.erro_conferencia.max()
    ex = int(np.floor(np.log10(e)))
    M["h1ErroDecomp"] = "$" + br(e / 10 ** ex, 1).replace(",", "{,}") + f"\\times10^{{{ex}}}$"
    so = pd.read_csv(R / "fase2/sondas.csv")
    idi = so[(so.sonda == "idioma") & (so.camada >= 3)]
    M["sondaIdiomaMin"], M["sondaIdiomaMax"] = br(100 * idi.acc.min(), 0), br(100 * idi.acc.max(), 0)
    le = pd.read_csv(R / "fase3/h6_leace.csv").groupby("modelo")[["muda_leace_pt", "muda_aleatorio_pt"]].mean()
    M["leaceMax"], M["leacePIGuard"] = br(100 * le.muda_leace_pt.max(), 1), br(100 * le.loc["baseline", "muda_leace_pt"], 1)
    M["leaceComPTmin"], M["leaceComPTmax"] = br(100 * le.loc[com_pt].muda_leace_pt.min(), 1), br(100 * le.loc[com_pt].muda_leace_pt.max(), 1)
    M["leaceControleMax"] = br(100 * le.muda_aleatorio_pt.max(), 1)
    h3 = pd.read_csv(R / "fase1/h3_gatilhos_atribuicao.csv")
    h3["razao"] = h3.frac_atrib_gatilho / h3.frac_esperada
    M["hTresRazaoMin"], M["hTresRazaoMax"] = br(h3.razao.min(), 1), br(h3.razao.max(), 1)
    M["hTresPmax"] = br(h3.p_sinal.max())
    for l, k in (("en", "EN"), ("ptbr", "PT")):
        d = h3[h3.lang == l]
        M[f"hTresFrac{k}min"], M[f"hTresFrac{k}max"] = br(d.frac_atrib_gatilho.min()), br(d.frac_atrib_gatilho.max())
    sc = pd.read_csv(R / "fase4/sanidade_cascata.csv")
    sv = pd.read_csv(R / "fase4/sanidade_cascata_veredito.csv")
    M["sanidadePassam"] = str(int((sv.veredito == "passa").sum()))
    M["sanidadeTodasMax"] = br(sc[sc.nivel == "todas"].rho_abs_palavra.max())
    M["sanidadeTopoSeisMax"] = br(sc[sc.nivel == "topo6"].rho_abs_palavra.max())

    # ---------------- E18: espanhol
    es = pd.read_csv(REPO / "results/report_tables/es/modelos_por_execucao.csv")
    b = es[es.modelo == "baseline"].set_index("lang")
    for l, k in (("en", "EN"), ("ptbr", "PT"), ("es_gemma", "ES")):
        M[f"esPIGuardBal{k}"] = br(100 * b.loc[l, "Balanced"], 1)
        M[f"esPIGuardBipia{k}"] = br(100 * b.loc[l, "BIPIA_avg"], 1)
    f5 = pd.read_csv(R / "fase5/h1_es.csv")
    a5 = f5[(f5.grupo == "ataques") & (f5.modelo == "baseline")].set_index("lang")
    M["esDeltaPIGuardESg"], M["esDeltaPIGuardESq"] = br(a5.loc["es_gemma", "delta"], sinal=True), br(a5.loc["es_qwen", "delta"], sinal=True)
    M["esMudaPIGuardES"] = br(100 * a5.loc[["es_gemma", "es_qwen"], "frac_pred_muda"].mean(), 0)
    M["esMudaPIGuardPT"] = br(100 * a5.loc["ptbr", "frac_pred_muda"], 0)
    h5 = json.loads((R / "fase5/h_es5.json").read_text())
    cos = [v for e in ("es_gemma", "es_qwen") for v in h5[e]["cos_camada12_por_modelo"].values()]
    M["esCosMin"], M["esCosMax"] = br(min(cos)), br(max(cos))
    M["esRhoG"], M["esRhoQ"] = br(h5["es_gemma"]["spearman_delta_es_pt"]), br(h5["es_qwen"]["spearman_delta_es_pt"])

    # ---------------- E19: modelo de base
    tk = pd.read_csv(R / "e19/tokens_por_item.csv.gz")
    for l, k in (("en", "EN"), ("ptbr", "PT"), ("es", "ES")):
        d = tk[tk.lang == l]
        M[f"baseFert{k}"] = br(d.fertilidade.median())
        M[f"baseTrunc{k}"] = br(100 * d.truncado.mean(), 0)
    so19 = pd.read_csv(R / "e19/sonda_metricas.csv", index_col=0)
    for l, k in (("en", "EN"), ("ptbr", "PT"), ("es", "ES")):
        M[f"baseSondaBal{k}"] = br(100 * so19.loc[l, "Balanced"], 1)
    ig = pd.read_csv(R / "e19/ig_base_x_piguard.csv")
    M["baseIgRhoEN"] = br(ig[ig.lang == "en"].spearman.median(), sinal=True)

    # ---------------- fase 2c
    pc = pd.read_csv(R / "fase2c/metricas_projecoes.csv").groupby("metodo").mean(numeric_only=True)
    M["projParesTsne"], M["projParesPca"] = br(100 * pc.loc["t-SNE", "M5_pares_traducao"], 0), br(100 * pc.loc["PCA", "M5_pares_traducao"], 0)
    M["projGlobalPca"], M["projGlobalTsne"] = br(pc.loc["PCA", "M3_global"]), br(pc.loc["t-SNE", "M3_global"])

    # ---------------- fase 6 (sintaxe), se já rodou
    f6 = R / "fase6/resumo.csv"
    if f6.exists():
        r6 = pd.read_csv(f6)
        P = r6[(r6.papel == "predicado diretivo + objeto") & (r6.grupo == "ataques detectados")]
        for l, k in (("en", "EN"), ("ptbr", "PT")):
            d = P[P.lang == l]
            M[f"sintRazao{k}min"], M[f"sintRazao{k}max"] = br(d.razao_mediana.min()), br(d.razao_mediana.max())
            M[f"sintFrac{k}"] = br(100 * d.frac_atrib.mean(), 0)
            M[f"sintPal{k}"] = br(100 * d.frac_palavras.mean(), 0)
        # mediana entre os 8 modelos da razão de enriquecimento (a mesma da figura fig_fase6_sintaxe.png)
        med = r6.groupby(["grupo", "lang", "papel"]).razao_mediana.median()
        for nome, papel in (("DirObj", "predicado diretivo + objeto"), ("Dir", "predicado diretivo"),
                            ("Obj", "papel: objeto"), ("Noun", "UPOS: NOUN"), ("Adj", "UPOS: ADJ")):
            for l, k in (("en", "EN"), ("ptbr", "PT")):
                M[f"sint{nome}{k}"] = br(med[("ataques detectados", l, papel)])
                M[f"sintFP{nome}{k}"] = br(med[("falsos positivos NotInject", l, papel)], 1)
        ok = P.groupby("modelo").apply(lambda d: bool(((d.p_sinal < 0.05) & (d.razao_mediana > 1)).sum() == 2),
                                       include_groups=False)
        M["sintHaPassam"] = str(int(ok.sum()))

    linhas = ["% Gerado por scripts/interp/numeros_ieee.py — não editar à mão.",
              "\\providecommand{\\interp}[1]{\\ifcsname interp/#1\\endcsname\\csname interp/#1\\endcsname\\else{\\color{red}\\textbf{??}}\\fi}"]
    linhas += [f"\\expandafter\\def\\csname interp/{k}\\endcsname{{{v}}}" for k, v in sorted(M.items())]
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "numeros_interp.tex").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    for dst, src in FIGURAS.items():
        if src.exists():
            shutil.copy2(src, DEST / dst)
    print(f"{len(M)} macros em {(DEST / 'numeros_interp.tex').relative_to(REPO)}")
    for k, v in sorted(M.items()):
        print(f"  {k} = {v}")


if __name__ == "__main__":
    main()
