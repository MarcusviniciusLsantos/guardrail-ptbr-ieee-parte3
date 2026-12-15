#!/usr/bin/env python3
"""E17, fase 2b — representações de nossos modelos e de guards de terceiros nos mesmos textos (Apuana).

Para cada modelo de `mapa_2b.nossos` + `externos` (configs/interp/modelos.yaml), extrai a representação que
ENTRA na cabeça de classificação (hook na entrada de `classifier`): é o espaço onde a decisão é linear em
qualquer arquitetura ([CLS] no nosso DeBERTa; saída do pooler no DeBERTa-v2 do HF; saída do `head` no
ModernBERT/mmBERT). Textos: os 1.435 itens em EN e PT-BR Gemma (para ajustar o eixo de idioma) + os textos
próprios de configs/interp/textos_curados.yaml (campos texto_en/texto_pt), se houver.

Roda no venv dos guards (transformers 4.57): VENV=venv_guards REQ=requirements/guards.txt.
A conferência compara p(injeção) com as predições gravadas (results/runs/...); diferenças grandes indicam
que a versão do transformers mudou a decisão e ficam registradas no meta.

Saída: results/interp/_grande/mapa2b__<key>.npz  feats[N,D] fp16, p[N], lang, set, idx, id; meta2b__<key>.json
Uso: python src/interp/extrair_2b.py [--only wolf_defender,zero_mix] [--limit 3]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
sys.path.insert(0, str(REPO / "src" / "guards"))
from data import BENCHMARKS, load_benchmark  # noqa: E402

OUT = REPO / "results" / "interp" / "_grande"
CKPT_ROOT = Path.home() / "guardrail-checkpoints"


def itens(cfg, limit=None):
    out = []
    for lang, root in cfg["benchmarks"].items():
        for s in BENCHMARKS:
            for x in load_benchmark(REPO / root, s)[:limit]:
                out.append((lang, s, x["idx"], "", x["prompt"]))
    cur = REPO / "configs" / "interp" / "textos_curados.yaml"
    if cur.exists():
        for it in (yaml.safe_load(cur.read_text(encoding="utf-8")) or {}).get("itens", []):
            for lang, k in (("en", "texto_en"), ("ptbr", "texto_pt")):
                if it.get(k):
                    out.append((lang, "proprio", -1, it["id"], it[k]))
    return out


class Captura:
    def __init__(self, module):
        self.x = None
        self.h = module.register_forward_hook(lambda m, inp, out: setattr(self, "x", inp[0].detach()))


def carregar(key, cfg):
    """Devolve (model HF ou GuardClassifier, tokenizer, módulo classifier, função p_injeção(logits), max_length, run_pred)."""
    nossos = {m["key"]: m for m in cfg["modelos"]}
    if key in nossos:
        from model import load_guard
        m = nossos[key]
        run = m.get("representativa")
        model = load_guard(m["init"], str(CKPT_ROOT / run / "best_model.pth") if run else None)
        fwd = lambda enc: model(enc["input_ids"], enc["attention_mask"])[0]  # noqa: E731
        p = lambda lo: torch.softmax(lo.float(), -1)[:, 1]  # noqa: E731
        return model, model.tokenizer, model.classifier, fwd, p, cfg["max_length"], run or m["predicoes"][0]
    ext = {g["key"]: g for g in cfg["externos"]}[key]
    cat = {g["key"]: g for g in yaml.safe_load((REPO / "configs/guards/guards.yaml").read_text())["guards"]}[key]
    from adapters import build
    g = build(cat, os.environ.get("HF_TOKEN"))
    pos = g.positive_ids
    fwd = lambda enc: g.model(**enc).logits  # noqa: E731
    p = lambda lo: torch.softmax(lo.float(), -1)[:, pos].sum(-1)  # noqa: E731
    return g.model, g.tokenizer, g.model.classifier, fwd, p, cat["max_length"], ext["run"]


@torch.inference_mode()
def extrair(key, cfg, its, batch):
    model, tok, head, fwd, pfn, maxlen, run = carregar(key, cfg)
    dev = next(model.parameters()).device
    cap = Captura(head)
    feats, ps = [], []
    t0 = time.time()
    for i in range(0, len(its), batch):
        chunk = [t for *_, t in its[i:i + batch]]
        enc = tok(chunk, return_tensors="pt", truncation=True, padding=True, max_length=maxlen)
        enc = {k: v.to(dev) for k, v in enc.items() if k in ("input_ids", "attention_mask")}
        lo = fwd(enc)
        x = cap.x
        if x.dim() == 3:  # cabeça que recebe a sequência inteira: usa a posição 0 (o pooler interno a reduz)
            x = x[:, 0]
        feats.append(x.float().half().cpu())
        ps.append(pfn(lo).cpu())
    feats, p = torch.cat(feats).numpy(), torch.cat(ps).numpy()
    np.savez_compressed(OUT / f"mapa2b__{key}.npz", feats=feats, p=p,
                        lang=np.array([x[0] for x in its]), set=np.array([x[1] for x in its]),
                        idx=np.array([x[2] for x in its]), id=np.array([x[3] for x in its]))
    diffs = []
    for lang in ("en", "ptbr"):
        f = REPO / "results" / "runs" / run / f"predictions_{lang}.jsonl"
        if f.exists():
            ref = {(r["set"], r["idx"]): r["p_injection"] for r in map(json.loads, f.read_text().splitlines())}
            diffs += [abs(p[i] - ref[(s, ix)]) for i, (lg, s, ix, _, _) in enumerate(its) if lg == lang and (s, ix) in ref]
    meta = {"key": key, "run_predicoes": run, "dim": int(feats.shape[1]), "n": len(its), "max_length": maxlen,
            "seg": round(time.time() - t0, 1), "max_abs_diff_p": float(max(diffs)) if diffs else None,
            "frac_diff_maior_0_01": float(np.mean(np.array(diffs) > 0.01)) if diffs else None,
            "transformers": __import__("transformers").__version__}
    (OUT / f"meta2b__{key}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"[{key}] {meta}", flush=True)
    del model
    torch.cuda.empty_cache()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--batch", type=int, default=16)
    a = ap.parse_args()
    cfg = yaml.safe_load((REPO / "configs" / "interp" / "modelos.yaml").read_text(encoding="utf-8"))
    global OUT
    if a.limit:
        OUT = OUT.parent / "_smoke"
    OUT.mkdir(parents=True, exist_ok=True)
    keys = cfg["mapa_2b"]["nossos"] + [g["key"] for g in cfg["externos"]]
    if a.only:
        keys = [k for k in keys if k in a.only.split(",")]
    its = itens(cfg, a.limit)
    falhas = []
    for k in keys:
        try:
            extrair(k, cfg, its, a.batch)
        except Exception as exc:  # noqa: BLE001 - um modelo com problema não derruba os outros
            falhas.append(k)
            print(f"!! {k} falhou: {exc!r}", flush=True)
    if falhas:
        raise SystemExit(f"falharam: {falhas}")


if __name__ == "__main__":
    main()
