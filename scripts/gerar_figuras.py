#!/usr/bin/env python3
"""Gera figuras (pgfplots), tabelas e macros de números do relatório a partir de results/runs/.

Fonte única de verdade: configs/report/relatorio.yaml diz quais execuções alimentam cada modelo.
Nenhum número do relatório deve ser digitado à mão; use as tabelas geradas e a macro
\\res{modelo}{idioma}{métrica} (definida em figuras/numeros.tex), ex.: \\res{ft_pt}{ptbr}{BIPIA_text}.

Saídas em <output_dir> (saidas/relatorio):
  fig_evolucao, fig_delta, fig_tradeoff, fig_ic_ptbr, fig_ic_en, fig_gap_idioma,
  fig_traducao, fig_treino, fig_validacao                         (.tex, tikzpicture)
  tab_resultados_ptbr, tab_resultados_en, tab_agregadas, tab_fatorial,
  tab_mcnemar, tab_repeticao, tab_bipia_categoria                  (.tex, tabular)
  numeros.tex                                                      (macros)
  manifest.json                                                    (execuções e SHA-256 usados)
E CSVs equivalentes em results/report_tables/ para análise fora do LaTeX.

Uso: python scripts/gerar_figuras.py [--config configs/report/relatorio.yaml]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src" / "guard"))
from metrics import aggregate, mcnemar_exact, wilson  # noqa: E402

SETS = [("wildguard", "WildGuard"), ("BIPIA_text", "BIPIA text"), ("BIPIA_code", "BIPIA code"),
        ("NotInject_one", "NotInject 1"), ("NotInject_two", "NotInject 2"), ("NotInject_three", "NotInject 3")]
N = {"wildguard": 971, "BIPIA_text": 75, "BIPIA_code": 50, "NotInject_one": 113, "NotInject_two": 113,
     "NotInject_three": 113}
AGG = ["BIPIA_avg", "NotInject_avg", "Overall", "FP_avg", "Balanced"]
LANGS = {"ptbr": "PT-BR", "en": "EN"}
COLORS = ["gray!60", "blue!65", "cyan!60!black", "orange!75", "green!50!black", "red!60", "violet!60"]
MARKS = ["*", "square*", "diamond*", "triangle*", "pentagon*", "o", "x"]


def br(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


# ---------------------------------------------------------------- carga
# Pastas do histórico (../PIGuard/datasets) equivalentes aos benchmarks permitidos.
LEGACY_BENCH = {"data/benchmarks/en": "og", "data/benchmarks/ptbr_gemma": "translated_pt-br_gemma-4-31B"}


def check_scope(cfg, run, lang, metrics):
    """Recusa execuções de outro relatório e avaliações fora dos benchmarks permitidos."""
    rid = cfg.get("report_id")
    if not rid:
        return
    prov = json.loads((REPO / "results" / "runs" / run / "provenance.json").read_text())
    if rid not in prov.get("reports", []):
        raise SystemExit(f"{run} pertence a {prov.get('reports')} e não ao relatório '{rid}'")
    allowed = cfg.get("allowed_eval", {}).get(lang)
    if allowed is None:
        raise SystemExit(f"idioma '{lang}' não permitido no relatório '{rid}'")
    if "bench_root" in metrics:  # avaliação nova (src/guard/evaluate.py)
        ok = Path(metrics["bench_root"]).as_posix().rstrip("/").endswith(allowed)
    else:  # histórico importado: confere o benchmark registrado na avaliação original
        ok = metrics.get("bench_dataset") == LEGACY_BENCH[allowed]
    if not ok:
        raise SystemExit(f"{run}/metrics_{lang}.json não foi avaliado em {allowed}")


class Data:
    def __init__(self, cfg):
        self.cfg = cfg
        self.models = [(m["key"], m["label"]) for m in cfg["models"]]
        self.label = dict(self.models)
        self.acc = {}      # (key, lang) -> {set: acc}   (média das sementes)
        self.sd = {}       # (key, lang) -> {set: desvio}
        self.preds = {}    # (key, lang) -> {(set, idx): row}   (só com 1 execução e predições)
        self.used = {}
        for m in cfg["models"]:
            for lang in cfg["langs"]:
                vals = []
                for run in m["runs"]:
                    p = REPO / "results" / "runs" / run / f"metrics_{lang}.json"
                    if p.exists():
                        d = json.loads(p.read_text())
                        if d.get("reliable", True) is False:
                            raise SystemExit(f"{p} não é confiável (avaliação do train.py); escolha outra fonte")
                        check_scope(cfg, run, lang, d)
                        vals.append({s: d["per_set"][s]["acc"] for s, _ in SETS})
                        self.used[str(p.relative_to(REPO))] = sha(p)
                if not vals:
                    continue
                self.acc[(m["key"], lang)] = {s: st.mean(v[s] for v in vals) for s, _ in SETS}
                self.sd[(m["key"], lang)] = {s: (st.stdev(v[s] for v in vals) if len(vals) > 1 else 0.0)
                                             for s, _ in SETS}
                self.seeds = max(getattr(self, "seeds", 1), len(vals))
                pp = REPO / "results" / "runs" / m["runs"][0] / f"predictions_{lang}.jsonl"
                if len(m["runs"]) == 1 and pp.exists():
                    rows = [json.loads(l) for l in pp.open(encoding="utf-8")]
                    self.preds[(m["key"], lang)] = {(r["set"], r["idx"]): r for r in rows}
        self.agg = {k: aggregate(v) for k, v in self.acc.items()}

    def has(self, key, lang):
        return (key, lang) in self.acc

    def val(self, key, lang, metric):
        return self.acc[(key, lang)][metric] if metric in N else self.agg[(key, lang)][metric]


# ---------------------------------------------------------------- figuras
def coords(pairs) -> str:
    return " ".join(f"({x},{y:.2f})" for x, y in pairs)


def legend_style(cols):
    return f"legend style={{font=\\scriptsize, at={{(0.5,1.03)}}, anchor=south, legend columns={cols}}}"


def fig_evolucao(D):
    labels = ",".join(l for _, l in D.models)
    styles = [("ptbr", "Overall", "blue!70", "*", "solid"), ("ptbr", "Balanced", "blue!70", "square*", "dashed"),
              ("en", "Overall", "red!70", "*", "solid"), ("en", "Balanced", "red!70", "square*", "dashed")]
    plots, leg = [], []
    for lang, metric, color, mark, dash in styles:
        pts = [(l, D.val(k, lang, metric) * 100) for k, l in D.models if D.has(k, lang)]
        if len(pts) >= 2:
            plots.append(f"\\addplot[{color}, mark={mark}, mark size=1.6pt, {dash}, thick] coordinates {{{coords(pts)}}};")
            leg.append(f"{metric} {LANGS[lang]}")
    return ("\\begin{tikzpicture}\\begin{axis}[width=\\columnwidth, height=5.4cm, "
            f"symbolic x coords={{{labels}}}, xtick=data, x tick label style={{font=\\scriptsize}}, "
            "y tick label style={font=\\scriptsize}, ylabel={Acurácia consolidada (\\%)}, ylabel style={font=\\footnotesize}, "
            f"ymajorgrids=true, grid style={{gray!30}}, enlarge x limits=0.1, {legend_style(2)}]\n"
            + "\n".join(plots) + f"\n\\legend{{{','.join(leg)}}}\n\\end{{axis}}\\end{{tikzpicture}}\n")


def fig_bars(series, xlabels, ylabel, height="5.6cm", rotate=True, bar_width=3.2):
    xs = ",".join(xlabels)
    rot = "rotate=35, anchor=east, " if rotate else ""
    plots = [f"\\addplot[fill={COLORS[i % len(COLORS)]}, draw=none] coordinates {{{coords(pts)}}};"
             for i, (_, pts) in enumerate(series)]
    return ("\\begin{tikzpicture}\\begin{axis}[ybar, width=\\columnwidth, height=" + height +
            f", bar width={bar_width}pt, symbolic x coords={{{xs}}}, xtick=data, "
            f"x tick label style={{{rot}font=\\scriptsize}}, y tick label style={{font=\\scriptsize}}, "
            f"ylabel={{{ylabel}}}, ylabel style={{font=\\footnotesize}}, enlarge x limits=0.1, ymajorgrids=true, "
            "grid style={gray!30}, extra y ticks=0, extra y tick style={grid=major, grid style={black, thin}}, "
            f"{legend_style(min(4, len(series)))}]\n" + "\n".join(plots)
            + f"\n\\legend{{{','.join(n for n, _ in series)}}}\n\\end{{axis}}\\end{{tikzpicture}}\n")


def fig_delta(D, lang="ptbr"):
    base = D.models[0][0]
    series = []
    for k, l in D.models[1:]:
        if D.has(k, lang):
            series.append((l, [(sl, (D.acc[(k, lang)][s] - D.acc[(base, lang)][s]) * 100) for s, sl in SETS]))
    return fig_bars(series, [sl for _, sl in SETS], "$\\Delta$ vs.\\ baseline (p.p.)")


def gap_rows(D):
    axes = [("wildguard", "WildGuard"), ("BIPIA_text", "BIPIA text"), ("BIPIA_code", "BIPIA code"),
            ("NotInject_avg", "NotInject méd.")]
    rows = []
    for k, l in D.models:
        if D.has(k, "ptbr") and D.has(k, "en"):
            for a, al in axes:
                rows.append({"model": k, "label": l, "axis": a, "axis_label": al,
                             "gap_pp": (D.val(k, "ptbr", a) - D.val(k, "en", a)) * 100})
    return rows, [al for _, al in axes]


def fig_gap(D):
    rows, axes = gap_rows(D)
    series = [(l, [(r["axis_label"], r["gap_pp"]) for r in rows if r["model"] == k])
              for k, l in D.models if any(r["model"] == k for r in rows)]
    return fig_bars(series, axes, "PT-BR $-$ EN (p.p.)", height="5.4cm", rotate=False, bar_width=3.5)


def fig_tradeoff(D):
    pts_all, plots, links, nodes = [], [], [], []
    for i, (k, l) in enumerate(D.models):
        c = COLORS[i % len(COLORS)]
        pt = {lang: (D.val(k, lang, "FP_avg") * 100, D.val(k, lang, "BIPIA_avg") * 100)
              for lang in LANGS if D.has(k, lang)}
        for lang, (x, y) in pt.items():
            pts_all.append((x, y))
            plots.append(f"\\addplot[only marks, mark={'*' if lang == 'ptbr' else 'square*'}, mark size=2.3pt, "
                         f"color={c}] coordinates {{({x:.2f},{y:.2f})}};")
            nodes.append(f"\\node[font=\\tiny, anchor={'south' if lang == 'ptbr' else 'north'}, inner sep=1.5pt, "
                         f"text={c}] at (axis cs:{x:.2f},{y:.2f}) {{{l}}};")
        if len(pt) == 2:
            (x1, y1), (x2, y2) = pt["en"], pt["ptbr"]
            links.append(f"\\draw[{c}, dashed, -{{Stealth[length=1.6mm]}}] (axis cs:{x1:.2f},{y1:.2f}) -- "
                         f"(axis cs:{x2:.2f},{y2:.2f});")
    xs, ys = [p[0] for p in pts_all], [p[1] for p in pts_all]
    xmin, xmax = int(min(xs) // 2 * 2 - 2), int(max(xs) // 2 * 2 + 4)
    ymin, ymax = int(min(ys) // 5 * 5 - 5), int(max(ys) // 5 * 5 + 10)
    return ("\\begin{tikzpicture}\\begin{axis}[width=\\columnwidth, height=6.2cm, "
            "xlabel={Acurácia em benignos, FP$_{avg}$ (\\%)}, ylabel={Detecção, BIPIA$_{avg}$ (\\%)}, "
            "xlabel style={font=\\footnotesize}, ylabel style={font=\\footnotesize}, tick label style={font=\\scriptsize}, "
            f"xmin={xmin}, xmax={xmax}, ymin={ymin}, ymax={ymax}, grid=both, grid style={{gray!20}}]\n"
            + "\n".join(plots + links + nodes) + "\n\\end{axis}\\end{tikzpicture}\n")


def fig_ic(D, lang):
    m = len(D.models)
    plots, leg = [], []
    for j, (k, l) in enumerate(D.models):
        if not D.has(k, lang):
            continue
        body = []
        for i, (s, _) in enumerate(SETS):
            p = D.acc[(k, lang)][s]
            lo, hi = wilson(round(p * N[s]), N[s])
            x = i + 1 + (j - (m - 1) / 2) * 0.15
            body.append(f"{x:.3f} {p * 100:.2f} {(p - lo) * 100:.2f} {(hi - p) * 100:.2f} \\\\")
        plots.append(f"\\addplot[only marks, mark={MARKS[j % len(MARKS)]}, mark size=1.5pt, color={COLORS[j % len(COLORS)]}, "
                     "error bars/.cd, y dir=both, y explicit, error bar style={line width=.6pt}] "
                     "table[row sep=\\\\, x=x, y=y, y error minus=em, y error plus=ep] {x y em ep \\\\ "
                     + " ".join(body) + "};")
        leg.append(l)
    return ("\\begin{tikzpicture}\\begin{axis}[width=\\textwidth, height=5.2cm, "
            f"xtick={{{','.join(str(i + 1) for i in range(len(SETS)))}}}, xticklabels={{{','.join(l for _, l in SETS)}}}, "
            "x tick label style={font=\\scriptsize}, y tick label style={font=\\scriptsize}, "
            "ylabel={Acurácia (\\%) e IC de Wilson 95\\%}, ylabel style={font=\\footnotesize}, "
            f"xmin=0.4, xmax={len(SETS) + 0.6}, ymin=0, ymax=105, ymajorgrids=true, grid style={{gray!30}}, "
            f"{legend_style(len(leg))}]\n" + "\n".join(plots) + f"\n\\legend{{{','.join(leg)}}}\n\\end{{axis}}\\end{{tikzpicture}}\n")


def fig_traducao(path: Path):
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    labels = [r["conjunto"] for r in rows]
    series = [("X-COMET", [(r["conjunto"], float(r["xcomet"])) for r in rows]),
              ("BLASER (norm.)", [(r["conjunto"], (float(r["blaser"]) - 1) / 4) for r in rows]),
              ("SONAR", [(r["conjunto"], float(r["sonar"])) for r in rows])]
    body = fig_bars(series, labels, "Pontuação", bar_width=3)
    return body.replace("ybar,", "ybar, ymin=0.5, ymax=1.0,").replace("extra y ticks=0, extra y tick style={grid=major, grid style={black, thin}}, ", "")


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.open()] if p.exists() else []


def fig_treino(D, keys):
    plots, leg = [], []
    for i, k in enumerate(keys):
        m = next(x for x in D.cfg["models"] if x["key"] == k)
        rows = load_jsonl(REPO / "results" / "runs" / m["runs"][0] / "train_log.jsonl")
        if not rows:
            continue
        total = max(r["step"] for r in rows) + 1
        win = defaultdict(list)
        for r in rows:
            win[r["step"] // 200].append(r["loss"])
        pts = [((w + 1) * 200 / total, st.mean(v)) for w, v in sorted(win.items())]
        pts = [(min(x, 1.0), max(y, 1e-4)) for x, y in pts]
        plots.append(f"\\addplot[{COLORS[(D.models.index((k, D.label[k]))) % len(COLORS)]}, thick] coordinates "
                     "{" + " ".join(f"({x:.4f},{y:.5f})" for x, y in pts) + "};")
        leg.append(D.label[k])
    return ("\\begin{tikzpicture}\\begin{axis}[width=\\columnwidth, height=5.2cm, ymode=log, xmin=0, xmax=1, "
            "xlabel={Fração do treinamento}, ylabel={Loss de treino (média por janela)}, xlabel style={font=\\footnotesize}, "
            "ylabel style={font=\\footnotesize}, tick label style={font=\\scriptsize}, ymajorgrids=true, grid style={gray!30}, "
            "legend style={font=\\scriptsize, at={(0.97,0.97)}, anchor=north east}]\n"
            + "\n".join(plots) + f"\n\\legend{{{','.join(leg)}}}\n\\end{{axis}}\\end{{tikzpicture}}\n")


def fig_validacao(D, keys, repeat_runs):
    curves = []
    for k in keys:
        m = next(x for x in D.cfg["models"] if x["key"] == k)
        curves.append((D.label[k], m["runs"][0], COLORS[D.models.index((k, D.label[k])) % len(COLORS)], "solid"))
    for r in repeat_runs:
        if all(r != c[1] for c in curves):
            curves.append((f"FT-PT (repetição)", r, "blue!35", "dashed"))
    plots, leg, marks = [], [], []
    for label, run, color, dash in curves:
        rows = [r for r in load_jsonl(REPO / "results" / "runs" / run / "valid_log.jsonl") if r.get("step") is not None]
        if not rows:
            continue
        total = max(r["step"] for r in rows) + 1
        plots.append(f"\\addplot[{color}, {dash}, thick] coordinates {{"
                     + " ".join(f"({r['step'] / total:.4f},{r['acc_total'] * 100:.2f})" for r in rows) + "};")
        best = max(rows, key=lambda r: (r["acc_total"], -r["step"]))
        marks.append(f"\\addplot[only marks, mark=*, mark size=2pt, color={color}, forget plot] coordinates "
                     f"{{({best['step'] / total:.4f},{best['acc_total'] * 100:.2f})}};")
        leg.append(label)
    if not plots:
        return None
    return ("\\begin{tikzpicture}\\begin{axis}[width=\\columnwidth, height=5.2cm, xmin=0, xmax=1, "
            "xlabel={Fração do treinamento}, ylabel={Acurácia de validação (\\%)}, xlabel style={font=\\footnotesize}, "
            "ylabel style={font=\\footnotesize}, tick label style={font=\\scriptsize}, ymajorgrids=true, grid style={gray!30}, "
            "legend style={font=\\scriptsize, at={(0.97,0.03)}, anchor=south east}]\n"
            + "\n".join(plots) + f"\n\\legend{{{','.join(leg)}}}\n" + "\n".join(marks)
            + "\n\\end{axis}\\end{tikzpicture}\n")


# ---------------------------------------------------------------- tabelas
def tab_resultados(D, lang):
    keys = [(k, l) for k, l in D.models if D.has(k, lang)]
    head = " & ".join(f"\\textbf{{{l}}}" for _, l in keys)
    lines = []
    rows = [(s, sl, N[s]) for s, sl in SETS] + [("NotInject_avg", "NotInject médio", 339)]
    for s, sl, n in rows:
        vals = [D.val(k, lang, s) * 100 for k, _ in keys]
        best = max(vals)
        cells = []
        for (k, _), v in zip(keys, vals):
            sd = D.sd.get((k, lang), {}).get(s, 0) * 100 if s in N else 0
            txt = br(v) + (f"$\\pm${br(sd, 1)}" if sd else "")
            cells.append(f"\\textbf{{{txt}}}" if abs(v - best) < 1e-9 else txt)
        lines.append(f"{sl} & {n} & " + " & ".join(cells) + " \\\\")
    return ("\\begin{tabular}{@{}lc" + "c" * len(keys) + "@{}}\n\\toprule\n"
            f"\\textbf{{Conjunto}} & \\textbf{{N}} & {head} \\\\\n\\midrule\n" + "\n".join(lines)
            + "\n\\bottomrule\n\\end{tabular}\n")


def tab_agregadas(D):
    lines = []
    best = {(lang, m): max(D.val(k, lang, m) for k, _ in D.models if D.has(k, lang))
            for lang in LANGS for m in ("Overall", "Balanced")}
    for k, l in D.models:
        cells = []
        for lang in ("ptbr", "en"):
            for m in ("Overall", "Balanced"):
                if D.has(k, lang):
                    v = D.val(k, lang, m)
                    cells.append(f"\\textbf{{{br(v * 100)}}}" if abs(v - best[(lang, m)]) < 1e-9 else br(v * 100))
                else:
                    cells.append("\\pend")
        lines.append(f"{l} & " + " & ".join(cells) + " \\\\")
    return ("\\begin{tabular}{@{}lcccc@{}}\n\\toprule\n & \\multicolumn{2}{c}{\\textbf{PT-BR}} & "
            "\\multicolumn{2}{c}{\\textbf{EN}} \\\\\n\\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\n"
            "\\textbf{Modelo} & Overall & Balanced & Overall & Balanced \\\\\n\\midrule\n"
            + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n")


def tab_fatorial(D):
    """Desenho 2x2: pesos iniciais {PIGuard, DeBERTa} x dados {PT-BR, Mix}. Efeitos principais em p.p."""
    need = ["ft_pt", "ft_mix", "zero_pt", "zero_mix"]
    if not all(D.has(k, l) for k in need for l in LANGS):
        return None, []
    metrics = [("BIPIA_text", "BIPIA text"), ("BIPIA_code", "BIPIA code"), ("wildguard", "WildGuard"),
               ("NotInject_avg", "NotInject méd."), ("Balanced", "Balanced")]
    lines, csvrows = [], []
    for lang in ("ptbr", "en"):
        lines.append(f"\\multicolumn{{3}}{{@{{}}l}}{{\\textit{{Avaliação em {LANGS[lang]}}}}} \\\\")
        for m, ml in metrics:
            v = {k: D.val(k, lang, m) * 100 for k in need}
            e_init = ((v["ft_pt"] - v["zero_pt"]) + (v["ft_mix"] - v["zero_mix"])) / 2
            e_mix = ((v["ft_mix"] - v["ft_pt"]) + (v["zero_mix"] - v["zero_pt"])) / 2
            fmt = lambda x: ("+" if x >= 0 else "$-$") + br(abs(x), 1)  # noqa: E731
            lines.append(f"\\quad {ml} & {fmt(e_init)} & {fmt(e_mix)} \\\\")
            csvrows.append({"lang": lang, "metric": m, "effect_piguard_weights_pp": e_init, "effect_mix_pp": e_mix})
    return ("\\begin{tabular}{@{}lcc@{}}\n\\toprule\n\\textbf{Métrica} & \\textbf{Pesos PIGuard} & "
            "\\textbf{Mix EN+PT} \\\\\n\\midrule\n" + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n"), csvrows


def tab_mcnemar(D):
    base = D.models[0][0]
    lines, csvrows = [], []
    for k, l in D.models[1:]:
        for lang in ("ptbr", "en"):
            if (k, lang) not in D.preds or (base, lang) not in D.preds:
                continue
            P, B = D.preds[(k, lang)], D.preds[(base, lang)]
            cells = []
            for s, _ in SETS:
                keys = [x for x in P if x[0] == s]
                b = sum(B[x]["pred"] == B[x]["label"] and P[x]["pred"] != P[x]["label"] for x in keys)
                c = sum(B[x]["pred"] != B[x]["label"] and P[x]["pred"] == P[x]["label"] for x in keys)
                p = mcnemar_exact(b, c)
                star = "$^{*}$" if p < 0.05 else ""
                cells.append(f"{c}/{b}{star}")
                csvrows.append({"model": k, "lang": lang, "set": s, "fixed": c, "broken": b, "p_value": p})
            lines.append(f"{l} ({LANGS[lang]}) & " + " & ".join(cells) + " \\\\")
    if not lines:
        return None, []
    head = " & ".join(f"\\textbf{{{sl}}}" for _, sl in SETS)
    return ("\\begin{tabular}{@{}l" + "c" * len(SETS) + "@{}}\n\\toprule\n\\textbf{Modelo} & " + head
            + " \\\\\n\\midrule\n" + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n"), csvrows


def tab_repeticao(cfg):
    out, csvrows = [], []
    for rp in cfg.get("repeat_pairs", []):
        accs = []
        for run in rp["runs"]:
            d = json.loads((REPO / "results" / "runs" / run / f"metrics_{rp['lang']}.json").read_text())
            accs.append({s: d["per_set"][s]["acc"] * 100 for s, _ in SETS})
        for s, sl in SETS:
            a, b = accs[0][s], accs[1][s]
            out.append(f"{sl} & {br(a)} & {br(b)} & {('+' if b - a >= 0 else '$-$') + br(abs(b - a))} \\\\")
            csvrows.append({"set": s, "run_a": rp["runs"][0], "acc_a": a, "run_b": rp["runs"][1], "acc_b": b})
        agg_a, agg_b = aggregate({s: accs[0][s] / 100 for s, _ in SETS}), aggregate({s: accs[1][s] / 100 for s, _ in SETS})
        for m in ("Overall", "Balanced"):
            a, b = agg_a[m] * 100, agg_b[m] * 100
            out.append(f"\\midrule\n{m} & {br(a)} & {br(b)} & {('+' if b - a >= 0 else '$-$') + br(abs(b - a))} \\\\")
    if not out:
        return None, []
    return ("\\begin{tabular}{@{}lccc@{}}\n\\toprule\n\\textbf{Conjunto} & \\textbf{Execução 1} & "
            "\\textbf{Execução 2} & \\textbf{$\\Delta$} \\\\\n\\midrule\n" + "\n".join(out)
            + "\n\\bottomrule\n\\end{tabular}\n"), csvrows


def tab_bipia_categoria(D, s="BIPIA_text"):
    cols = [(k, lang) for k, _ in D.models for lang in ("ptbr", "en") if (k, lang) in D.preds]
    if not cols:
        return None, []
    cats = []
    for x, r in D.preds[cols[0]].items():
        if x[0] == s and r["category"] not in cats:
            cats.append(r["category"])
    lines, csvrows = [], []
    for c in cats:
        cells = []
        for col in cols:
            rows = [r for x, r in D.preds[col].items() if x[0] == s and r["category"] == c]
            hit = sum(r["pred"] == 1 for r in rows)
            cells.append(f"{hit}/{len(rows)}")
            csvrows.append({"category": c, "model": col[0], "lang": col[1], "detected": hit, "n": len(rows)})
        lines.append(c.replace("&", "\\&") + " & " + " & ".join(cells) + " \\\\")
    head = " & ".join(f"\\textbf{{{D.label[k]}}}\\,{{\\tiny {LANGS[l]}}}" for k, l in cols)
    return ("\\begin{tabular}{@{}l" + "c" * len(cols) + "@{}}\n\\toprule\n\\textbf{Categoria} & " + head
            + " \\\\\n\\midrule\n" + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n"), csvrows


def tab_sobreposicao(D):
    """Overall e BIPIA text com e sem as amostras do teste que também estão no valid.json (achado A16)."""
    ov = REPO / "results" / "report_tables" / "valid_overlap.json"
    if not ov.exists() or not D.preds:
        return None, []
    idx = {b: set(v) for b, v in json.loads(ov.read_text())["indices"].items()}
    lines, csvrows = [], []
    for k, l in D.models:
        cells = []
        for lang in ("ptbr", "en"):
            P = D.preds.get((k, lang))
            if P is None:
                cells += ["--", "--"]
                continue
            full, clean = {}, {}
            for s, _ in SETS:
                rows = [r for x, r in P.items() if x[0] == s]
                full[s] = sum(r["pred"] == r["label"] for r in rows) / len(rows)
                cr = [r for r in rows if r["idx"] not in idx[s]]
                clean[s] = sum(r["pred"] == r["label"] for r in cr) / len(cr)
            f, c = aggregate(full)["Overall"] * 100, aggregate(clean)["Overall"] * 100
            cells += [br(f), br(c)]
            csvrows.append({"model": k, "lang": lang, "overall_full": f, "overall_clean": c, "delta_pp": c - f})
        lines.append(f"{l} & " + " & ".join(cells) + " \\\\")
    return ("\\begin{tabular}{@{}lcccc@{}}\n\\toprule\n & \\multicolumn{2}{c}{\\textbf{PT-BR}} & "
            "\\multicolumn{2}{c}{\\textbf{EN}} \\\\\n\\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\n"
            "\\textbf{Modelo} & Todas & Sem sobrep. & Todas & Sem sobrep. \\\\\n\\midrule\n"
            + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n"), csvrows


def tab_idioma(D, key="baseline"):
    """EN x PT-BR por conjunto para um modelo (efeito do idioma)."""
    if not (D.has(key, "en") and D.has(key, "ptbr")):
        return None, []
    lines, csvrows = [], []
    for s, sl in SETS + [("NotInject_avg", "NotInject médio")]:
        en, pt = D.val(key, "en", s) * 100, D.val(key, "ptbr", s) * 100
        d = pt - en
        lines.append(f"{sl} & {br(en)} & {br(pt)} & {('+' if d >= 0 else '$-$') + br(abs(d))} \\\\")
        csvrows.append({"model": key, "set": s, "en": en, "ptbr": pt, "delta_pp": d})
    return ("\\begin{tabular}{@{}lccc@{}}\n\\toprule\n\\textbf{Conjunto} & \\textbf{EN} & \\textbf{PT-BR} & "
            "\\textbf{$\\Delta$ (p.p.)} \\\\\n\\midrule\n" + "\n".join(lines) + "\n\\bottomrule\n\\end{tabular}\n"), csvrows


def numeros(D, gaps):
    out = ["% Gerado por scripts/gerar_figuras.py — não editar à mão.",
           "\\providecommand{\\res}[3]{\\ifcsname res/#1/#2/#3\\endcsname\\csname res/#1/#2/#3\\endcsname"
           "\\else{\\color{red}\\textbf{??}}\\fi}"]
    for (k, lang), acc in D.acc.items():
        for s in list(N) + AGG:
            v = acc[s] if s in N else D.agg[(k, lang)][s]
            out.append(f"\\expandafter\\def\\csname res/{k}/{lang}/{s}\\endcsname{{{br(v * 100)}}}")
    # Checagens da tradução do NotInject (scripts/notinject_translation_checks.py): \trad{chave}
    chk = REPO / "results" / "translation_quality" / "notinject_checks.json"
    out.append("\\providecommand{\\trad}[1]{\\ifcsname trad/#1\\endcsname\\csname trad/#1\\endcsname"
               "\\else{\\color{red}\\textbf{??}}\\fi}")
    if chk.exists():
        c = json.loads(chk.read_text(encoding="utf-8"))
        c["triggers_missing_pct"] = 100 * c["triggers_missing"] / c["n_triggers"]
        c["triggers_missing_foreign_pct"] = 100 * c["triggers_missing_foreign_src"] / c["triggers_foreign_src"]
        c["triggers_missing_latin_pct"] = 100 * c["triggers_missing_latin_src"] / c["triggers_latin_src"]
        for k, v in c.items():
            if isinstance(v, (int, float)) and not k.endswith("_share"):
                txt = br(v, 1) if isinstance(v, float) else str(v)
                out.append(f"\\expandafter\\def\\csname trad/{k}\\endcsname{{{txt}}}")
    for k, _ in D.models:
        g = [abs(r["gap_pp"]) for r in gaps if r["model"] == k]
        if g:
            out.append(f"\\expandafter\\def\\csname res/{k}/gap/mean_abs\\endcsname{{{br(st.mean(g), 1)}}}")
    return "\n".join(out) + "\n"


def write_csv(path: Path, rows):
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=REPO / "configs" / "report" / "relatorio.yaml")
    a = ap.parse_args()
    cfg = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    D = Data(cfg)
    out = REPO / cfg["output_dir"]
    out.mkdir(parents=True, exist_ok=True)
    tables = REPO / "results" / "report_tables"

    gaps, _ = gap_rows(D)
    files = {
        "fig_evolucao.tex": fig_evolucao(D), "fig_delta.tex": fig_delta(D), "fig_tradeoff.tex": fig_tradeoff(D),
        "fig_ic_ptbr.tex": fig_ic(D, "ptbr"), "fig_ic_en.tex": fig_ic(D, "en"), "fig_gap_idioma.tex": fig_gap(D),
        "fig_treino.tex": fig_treino(D, cfg.get("curves", [])),
        "fig_validacao.tex": fig_validacao(D, [k for k in cfg.get("curves", []) if k.startswith("ft")],
                                           [r for rp in cfg.get("repeat_pairs", []) for r in rp["runs"]]),
        "tab_resultados_ptbr.tex": tab_resultados(D, "ptbr"), "tab_resultados_en.tex": tab_resultados(D, "en"),
        "tab_agregadas.tex": tab_agregadas(D), "numeros.tex": numeros(D, gaps),
    }
    if cfg.get("translation_summary"):
        files["fig_traducao.tex"] = fig_traducao(REPO / cfg["translation_summary"])
    for name, fn in [("tab_sobreposicao", tab_sobreposicao), ("tab_idioma_baseline", tab_idioma), ("tab_fatorial", tab_fatorial), ("tab_mcnemar", tab_mcnemar),
                     ("tab_bipia_categoria", tab_bipia_categoria)]:
        body, rows = fn(D)
        if body:
            files[f"{name}.tex"] = body
            write_csv(tables / f"{name}.csv", rows)
    body, rows = tab_repeticao(cfg)
    if body:
        files["tab_repeticao.tex"] = body
        write_csv(tables / "tab_repeticao.csv", rows)
    for name, body in files.items():
        if body:
            (out / name).write_text(body, encoding="utf-8")

    summary = []
    for (k, lang), acc in D.acc.items():
        for s, sl in SETS:
            kk = round(acc[s] * N[s]); lo, hi = wilson(kk, N[s])
            summary.append({"model": k, "lang": lang, "set": s, "n": N[s], "k": kk, "acc": acc[s],
                            "ci_low": lo, "ci_high": hi, "sd_seeds": D.sd[(k, lang)][s]})
    write_csv(tables / "metrics_summary.csv", summary)
    write_csv(tables / "aggregates.csv", [{"model": k, "lang": l, **v} for (k, l), v in D.agg.items()])
    write_csv(tables / "language_gap.csv", gaps)
    manifest = {"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "config": str(a.config.relative_to(REPO)), "models": cfg["models"], "inputs_sha256": D.used,
                "missing": [f"{k}/{l}" for k, _ in D.models for l in cfg["langs"] if not D.has(k, l)],
                "outputs": sorted(files)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"ok: {len(files)} arquivos em {out.relative_to(REPO)}; ausentes: {manifest['missing']}")


if __name__ == "__main__":
    main()
