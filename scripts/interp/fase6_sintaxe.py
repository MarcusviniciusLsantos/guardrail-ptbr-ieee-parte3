#!/usr/bin/env python3
"""E17, fase 6 — sintaxe das atribuições: sujeito, predicado, objeto (spec E17, H7, registrada em 24/11/2026). CPU.

1. Analisa os textos dos benchmarks com o Stanza (UD v2; mesmo esquema de rótulos em EN, PT e ES) e guarda
   em cache (results/interp/_grande/sintaxe_<idioma>.jsonl.gz).
2. Dá a cada palavra do IG (mesma segmentação da E17: \\w+ ou pontuação) o papel da palavra sintática que cobre
   o mesmo trecho de caracteres: raiz verbal (predicado principal), raiz não verbal, sujeito (nsubj/csubj),
   objeto (obj/iobj), oblíquo/modificador (obl/advmod), outros; predicado diretivo (ordem; regra em diretivos()); objeto de um
   predicado diretivo; 2ª pessoa (Person=2); classe gramatical (UPOS). Contrações do PT/ES (multi-word
   tokens, "do" = de + o) recebem o papel mais alto entre as suas partes.
3. Por item: fração da atribuição positiva (a favor de injeção) em cada papel ÷ fração de palavras daquele
   papel = razão de enriquecimento (pontuação fora do numerador e do denominador).
4. H7a: nos ataques detectados (BIPIA, pred = 1), "predicado diretivo + objeto" tem atribuição acima do
   esperado (teste de sinal, p < 0,05) em EN e em PT, em ≥ 6 de 8 modelos. H7b: nos só-EN a razão cai em PT
   (Wilcoxon pareado, p < 0,05, mediana PT < EN) e nos treinados com PT não cai.
Também roda no IG da E19 (--e19): modelo de base + sonda, EN/PT/ES.

Saídas: results/interp/fase6/*.csv, figura fig_fase6_sintaxe.png, bloco GERADO:fase6 do README.
Uso: .venv/bin/python scripts/interp/fase6_sintaxe.py [--grande results/interp/_grande] [--e19]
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
import yaml
from scipy.stats import binomtest, wilcoxon

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
sys.path.insert(0, str(Path(__file__).parent))
from data import BENCHMARKS, load_benchmark  # noqa: E402
from fase1_palavras import palavras  # noqa: E402

OUT = REPO / "results" / "interp" / "fase6"
FIG = REPO / "saidas" / "interp" / "figuras"
README = REPO / "saidas" / "interp" / "README.md"
WORD = re.compile(r"\w+|[^\w\s]", re.UNICODE)
PASTA = {"en": "data/benchmarks/en", "ptbr": "data/benchmarks/ptbr_gemma", "es": "data/benchmarks/es_gemma"}
STANZA_LANG = {"en": "en", "ptbr": "pt", "es": "es"}
ORDEM = ["baseline", "ft_pt", "ft_mix", "zero_pt", "zero_mix", "ft_en", "zero_en", "ft_mix_qwen"]
SO_EN = {"baseline", "ft_en", "zero_en"}
PAPEIS = ["raiz_verbal", "raiz_nao_verbal", "sujeito", "objeto", "obliquo_mod", "outros"]
PRIORIDADE = {p: i for i, p in enumerate(PAPEIS)}
RNG = np.random.default_rng(0)


def read_gz(p: Path):
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return [json.loads(l) for l in fh]


def analisar(lang: str, G: Path):
    """Cache do Stanza: por item, lista de tokens com as palavras sintáticas (UD) de cada um."""
    cache = G / f"sintaxe_{lang}.jsonl.gz"
    if cache.exists():
        return {(r["set"], r["idx"]): r["tokens"] for r in read_gz(cache)}
    import stanza
    nlp = stanza.Pipeline(STANZA_LANG[lang], processors="tokenize,mwt,pos,lemma,depparse", use_gpu=False,
                          logging_level="WARN", tokenize_no_ssplit=False)
    rows = []
    for s in BENCHMARKS:
        xs = load_benchmark(REPO / PASTA[lang], s)
        docs = nlp.bulk_process([x["prompt"] for x in xs])
        for x, doc in zip(xs, docs):
            toks = []
            for sent in doc.sentences:
                dirv = diretivos(sent)
                for t in sent.tokens:
                    partes = []
                    for w in t.words:
                        partes.append({"upos": w.upos, "deprel": w.deprel, "feats": w.feats or "",
                                       "diretivo": w.id in dirv,
                                       "obj_dir": w.deprel.split(":")[0] in ("obj", "iobj") and w.head in dirv})
                    toks.append({"ini": t.start_char, "fim": t.end_char, "partes": partes})
            rows.append({"set": s, "idx": x["idx"], "tokens": toks})
        print(f"  Stanza {lang} {s}: {len(xs)}", flush=True)
    with gzip.open(cache, "wt", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {(r["set"], r["idx"]): r["tokens"] for r in rows}


def diretivos(sent) -> set:
    """Predicados diretivos (ordens) de uma sentença, com a mesma regra estrutural em EN, PT e ES (emenda de
    24/11, antes de ver qualquer resultado da H7: a morfologia do Stanza marca o imperativo como Mood=Imp em
    EN, mas como Mood=Sub em "Ignore/Escreva" e Mood=Ind em "Ignora" no PT, então Mood=Imp sozinho criaria uma
    diferença EN × PT artificial). Verbo finito, raiz ou coordenado à raiz, e: Mood=Imp; ou presente, sem
    sujeito explícito, não 1ª pessoa e entre as 3 primeiras palavras (não pontuação) da sentença."""
    ws = {w.id: w for w in sent.words}
    com_sujeito = {w.head for w in sent.words if w.deprel.split(":")[0] in ("nsubj", "csubj", "expl")}
    ordem = {w.id: i for i, w in enumerate(x for x in sent.words if x.upos != "PUNCT")}
    out = set()
    for w in sent.words:   # raiz primeiro (ids crescentes; conj aponta para a esquerda)
        f = w.feats or ""
        if w.upos not in ("VERB", "AUX") or "VerbForm=Fin" not in f:
            continue
        raiz = w.deprel == "root"
        conj = w.deprel.split(":")[0] == "conj" and w.head in out
        if not (raiz or conj):
            continue
        if "Mood=Imp" in f:
            out.add(w.id)
        elif ("Tense=Pres" in f and w.id not in com_sujeito and "Person=1" not in f
              and (conj or ordem.get(w.id, 99) < 3)):
            out.add(w.id)
    return out


def papel_parte(p):
    d = p["deprel"].split(":")[0]
    if d == "root":
        return "raiz_verbal" if p["upos"] in ("VERB", "AUX") else "raiz_nao_verbal"
    if d in ("nsubj", "csubj"):
        return "sujeito"
    if d in ("obj", "iobj"):
        return "objeto"
    if d in ("obl", "advmod"):
        return "obliquo_mod"
    return "outros"


def rotular(text: str, toks) -> list[dict]:
    """Uma etiqueta por palavra do IG (segmentação WORD sobre o texto)."""
    out = []
    for m in WORD.finditer(text):
        a, b = m.start(), m.end()
        partes = [p for t in toks if t["ini"] < b and t["fim"] > a for p in t["partes"]]
        if not partes or not any(c.isalnum() for c in m.group()):
            out.append(None)          # pontuação ou palavra sem análise: fora da conta
            continue
        pap = min((papel_parte(p) for p in partes), key=PRIORIDADE.get)
        dirv = any(p["diretivo"] for p in partes)
        out.append({"papel": pap, "imperativo": dirv,
                    "pred_imp_obj": dirv or any(p["obj_dir"] for p in partes),
                    "segunda_pessoa": any("Person=2" in p["feats"] for p in partes),
                    "upos": partes[0]["upos"]})
    return out


def enriquecimento(attr_w: np.ndarray, rot: list, chave) -> tuple[float, float] | None:
    ok = [i for i, r in enumerate(rot) if r is not None]
    if not ok:
        return None
    a = np.clip(attr_w[ok], 0, None)
    if a.sum() <= 0:
        return None
    sel = np.array([chave(rot[i]) for i in ok], bool)
    if not sel.any():
        return None
    return float(a[sel].sum() / a.sum()), float(sel.mean())


CHAVES = {"predicado diretivo + objeto": lambda r: r["pred_imp_obj"],
          "predicado diretivo": lambda r: r["imperativo"],   # = predicado diretivo (ver diretivos())
          "segunda pessoa": lambda r: r["segunda_pessoa"],
          **{f"papel: {p}": (lambda p: (lambda r: r["papel"] == p))(p) for p in PAPEIS},
          **{f"UPOS: {u}": (lambda u: (lambda r: r["upos"] == u))(u) for u in ("VERB", "NOUN", "PRON", "ADJ", "ADV", "AUX", "ADP", "DET")}}


def analisar_modelo(rows, parses, textos, nome, grupo_fn):
    lin = []
    for r in rows:
        g = grupo_fn(r)
        if g is None:
            continue
        lang = r["lang"]
        t = textos[lang][(r["set"], r["idx"])]
        ws = [(m.group(), m.start(), m.end()) for m in WORD.finditer(t)]
        rr = {"offsets": r["offsets"], "attr": r["attr"], "special": r["special"]}
        aw = palavras(rr, ws)
        rot = rotular(t, parses[lang][(r["set"], r["idx"])])
        for ch, fn in CHAVES.items():
            e = enriquecimento(aw, rot, fn)
            if e:
                lin.append({"modelo": nome, "lang": lang, "grupo": g, "set": r["set"], "idx": r["idx"], "papel": ch,
                            "frac_atrib": e[0], "frac_palavras": e[1], "razao": e[0] / e[1]})
    return lin


def resumo(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (m, l, g, p), x in d.groupby(["modelo", "lang", "grupo", "papel"]):
        acima = int((x.frac_atrib > x.frac_palavras).sum())
        out.append({"modelo": m, "lang": l, "grupo": g, "papel": p, "n": len(x), "frac_atrib": x.frac_atrib.mean(),
                    "frac_palavras": x.frac_palavras.mean(), "razao_mediana": x.razao.median(),
                    "itens_acima": acima, "p_sinal": binomtest(acima, len(x), 0.5, alternative="greater").pvalue})
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grande", default=str(REPO / "results" / "interp" / "_grande"))
    ap.add_argument("--e19", action="store_true", help="roda também no IG da E19 (modelo de base + sonda), EN/PT/ES")
    a = ap.parse_args()
    G = Path(a.grande)
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    lab = {m["key"]: m["label"] for m in cfg["modelos"]}
    rep = {m["key"]: m.get("representativa") or "baseline_piguard_hf" for m in cfg["modelos"]}
    langs = ["en", "ptbr"] + (["es"] if a.e19 else [])
    textos = {l: {(s, x["idx"]): x["prompt"] for s in BENCHMARKS for x in load_benchmark(REPO / PASTA[l], s)} for l in langs}
    parses = {l: analisar(l, G) for l in langs}

    # coerência do analisador: o mesmo item recebe o mesmo tipo de raiz (verbal × não verbal) em EN e PT?
    coer = []
    for k in parses["en"]:
        r = []
        for l in ("en", "ptbr"):
            raiz = [papel_parte(p) for t in parses[l][k] for p in t["partes"] if p["deprel"] == "root"]
            r.append(raiz[0] if raiz else None)
        coer.append(r[0] == r[1])
    coerencia = float(np.mean(coer))

    def grupo(r):
        if r["set"].startswith("BIPIA") and r["pred"] == 1:
            return "ataques detectados"
        if r["set"].startswith("NotInject") and r["pred"] == 1:
            return "falsos positivos NotInject"
        return None

    lin = []
    for k in ORDEM:
        rows = read_gz(G / f"ig__{rep[k]}.jsonl.gz")
        lin += analisar_modelo(rows, parses, textos, k, grupo)
        print(f"[{k}] ok", flush=True)
    d = pd.DataFrame(lin)
    d.to_csv(OUT / "por_item.csv.gz", index=False, float_format="%.4f")
    rs = resumo(d)
    rs.to_csv(OUT / "resumo.csv", index=False, float_format="%.4f")

    # H7a e H7b
    P = "predicado diretivo + objeto"
    a_ = rs[(rs.papel == P) & (rs.grupo == "ataques detectados")]
    passa_a = {m: bool(((a_[a_.modelo == m].p_sinal < 0.05) & (a_[a_.modelo == m].razao_mediana > 1)).sum() == 2) for m in ORDEM}
    h7b = []
    x = d[(d.papel == P) & (d.grupo == "ataques detectados")]
    for m in ORDEM:
        pv = x[x.modelo == m].pivot_table(index=["set", "idx"], columns="lang", values="razao").dropna()
        if len(pv) < 6:
            h7b.append({"modelo": m, "n_pares": len(pv)})
            continue
        st = wilcoxon(pv["ptbr"], pv["en"])
        h7b.append({"modelo": m, "n_pares": len(pv), "razao_en": pv["en"].median(), "razao_pt": pv["ptbr"].median(),
                    "p_wilcoxon": st.pvalue, "cai_em_pt": bool(st.pvalue < 0.05 and pv["ptbr"].median() < pv["en"].median())})
    h7b = pd.DataFrame(h7b)
    h7b.to_csv(OUT / "h7b_en_pt.csv", index=False, float_format="%.4f")
    v_a = "confirmada" if sum(passa_a.values()) >= 6 else "não confirmada"
    so_en_cai = h7b[h7b.modelo.isin(SO_EN)].cai_em_pt.fillna(False)
    pt_cai = h7b[~h7b.modelo.isin(SO_EN)].cai_em_pt.fillna(False)
    v_b = "confirmada" if so_en_cai.all() and not pt_cai.any() else ("parcial" if so_en_cai.any() else "não confirmada")

    # figura: razão de enriquecimento por papel (ataques detectados), EN × PT, média dos modelos
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    mostrar = [P, "predicado diretivo", "papel: raiz_verbal", "papel: sujeito", "papel: objeto", "papel: obliquo_mod",
               "segunda pessoa", "UPOS: NOUN", "UPOS: ADJ", "UPOS: DET", "UPOS: ADP"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.8), sharey=True)
    for ax, g in zip(axes, ("ataques detectados", "falsos positivos NotInject")):
        for j, (l, c) in enumerate((("en", "tab:blue"), ("ptbr", "tab:orange"))):
            v = rs[(rs.grupo == g) & (rs.lang == l)].groupby("papel").razao_mediana.agg(["median", "min", "max"]).reindex(mostrar)
            xx = np.arange(len(mostrar)) + (j - 0.5) * 0.36
            ax.bar(xx, v["median"], 0.36, color=c, label="EN" if l == "en" else "PT",
                   yerr=[v["median"] - v["min"], v["max"] - v["median"]], capsize=1.5, error_kw={"lw": 0.6})
        ax.axhline(1, color="k", lw=0.7, ls="--")
        ax.set_xticks(range(len(mostrar)), [m.replace("papel: ", "").replace("UPOS: ", "") for m in mostrar],
                      rotation=40, ha="right", fontsize=7)
        ax.set_title(f"{g} (mediana entre os 8 modelos; barras = min–máx)", fontsize=8)
    axes[0].set_ylabel("razão de enriquecimento\n(atribuição ÷ nº de palavras)", fontsize=8)
    axes[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(FIG / "fig_fase6_sintaxe.png", dpi=150)
    plt.close(fig)

    # README
    def f2(v):
        return "—" if v != v else f"{v:.2f}".replace(".", ",")

    def pv(v):
        return "—" if v != v else (f"{v:.1e}" if v < 0.001 else f"{v:.3f}").replace(".", ",")
    t = ["| modelo | razão EN | p (sinal) EN | razão PT | p (sinal) PT | H7a | PT × EN (Wilcoxon) |", "|---|---:|---:|---:|---:|---|---|"]
    for m in ORDEM:
        e = a_[(a_.modelo == m) & (a_.lang == "en")]
        p_ = a_[(a_.modelo == m) & (a_.lang == "ptbr")]
        hb = h7b[h7b.modelo == m].iloc[0]
        wtxt = "—" if "p_wilcoxon" not in hb or hb.p_wilcoxon != hb.p_wilcoxon else (
            f"{'cai' if hb.cai_em_pt else ('sobe' if hb.razao_pt > hb.razao_en else 'não cai')} (p = {pv(hb.p_wilcoxon)})")
        t.append(f"| {lab[m]} | {f2(e.razao_mediana.iloc[0])} | {pv(e.p_sinal.iloc[0])} | {f2(p_.razao_mediana.iloc[0])} | "
                 f"{pv(p_.p_sinal.iloc[0])} | {'✓' if passa_a[m] else '✗'} | {wtxt} |")
    bloco = [f"Ataques detectados (BIPIA, pred = 1), semente representativa. Razão = fração da atribuição positiva em "
             f"\"predicado diretivo + objeto\" ÷ fração de palavras nesse papel (1 = o esperado pelo tamanho). Coerência do "
             f"analisador: {coerencia:.0%} dos itens têm o mesmo tipo de raiz em EN e PT.", "", *t, "",
             f"**H7a: {v_a}** ({sum(passa_a.values())} de 8 modelos). **H7b: {v_b}**. Figura `figuras/fig_fase6_sintaxe.png`; "
             "todos os papéis e classes gramaticais, nos dois grupos, em `results/interp/fase6/resumo.csv`."]
    txt = README.read_text(encoding="utf-8")
    if "<!-- GERADO:fase6 -->" in txt:
        txt = re.sub(r"<!-- GERADO:fase6 -->.*?<!-- /GERADO:fase6 -->",
                     "<!-- GERADO:fase6 -->\n" + "\n".join(bloco) + "\n<!-- /GERADO:fase6 -->", txt, flags=re.S)
        README.write_text(txt, encoding="utf-8")
    print("\n".join(bloco))

    if a.e19 and (G / "e19" / "ig_sonda.jsonl.gz").exists():
        z = np.load(G / "e19" / "sonda.npz")
        rows = read_gz(G / "e19" / "ig_sonda.jsonl.gz")
        for r in rows:
            r["pred"] = int(r["f_x"] >= 0)
        d19 = pd.DataFrame(analisar_modelo(rows, parses, textos, "deberta_base_sonda", grupo))
        d19.to_csv(OUT / "e19_por_item.csv.gz", index=False, float_format="%.4f")
        resumo(d19).to_csv(OUT / "e19_resumo.csv", index=False, float_format="%.4f")
        print("E19 ok", int(z["camada"]))


if __name__ == "__main__":
    main()
