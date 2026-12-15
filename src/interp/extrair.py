#!/usr/bin/env python3
"""E17, fases 1–2 — extração no Apuana (spec docs/specs/interp/E17-interpretabilidade-en-ptbr.md).

Para um modelo de configs/interp/modelos.yaml:
  representações  [CLS] das 13 camadas (todas as sementes) e média dos tokens (só a representativa),
                  logits e o eixo de decisão d = w_inj − w_ben da cabeça (decisão = d·h_CLS^(12) + b, exata);
  atribuições     Integrated Gradients por subtoken (semente representativa), alvo = logit_inj − logit_ben,
                  com offsets de caractere para somar por palavra depois;
  fidelidade      ERASER: comprehensiveness/sufficiency apagando/mantendo os 20% de subtokens mais
                  importantes para a classe prevista, contra o mesmo nº de subtokens aleatórios;
  sanidade        Adebayo et al.: IG com cabeça + última camada aleatorizadas em 200 itens (correlação
                  de Spearman com a atribuição original deve cair). Teste fraco (17/11); a versão em cascata
                  (--sanidade-cascata) aleatoriza de cima para baixo e grava as atribuições completas.
E, uma vez só (--alinhar): alinhamento de palavras EN↔PT com SimAlign (XLM-R, itermax e interseção).
E18 (--idiomas-extra es_gemma,es_qwen): só representações (todas as sementes, sem IG) nos benchmarks
`benchmarks_extra` do YAML, gravadas com prefixo próprio (hidden_es__<run>.npz, meta_es__<run>.json) para
não sobrescrever as de EN/PT; a conferência usa as predições de results/runs/esbench__<run>/.

Saídas em results/interp/_grande/ (fora do git; SHA-256 em results/interp/LARGE_FILES.md):
  hidden__<run>.npz           cls[N,13,H] fp16, (mean[N,13,H] fp16), logits[N,2], set, idx, lang, d, b
  ig__<run>.jsonl.gz          por item: set, idx, lang, ids, offsets, attr, delta, f_x, f_base, fidelidade
  sanidade__<run>.jsonl.gz    por item da subamostra: spearman(original, aleatorizado)
  alinhamento.jsonl.gz        por item: palavras EN/PT com spans, pares itermax e inter
  meta__<run>.json            versões, tempos, conferência das predições contra results/runs

Uso (no cluster, via cluster/submit.sh interp ...):
  python src/interp/extrair.py --model-index 3          # modelo nº 3 do YAML: todas as sementes + IG
  python src/interp/extrair.py --model zero_mix
  python src/interp/extrair.py --alinhar
  python src/interp/extrair.py --model-index 3 --sanidade-cascata   # sanidade em cascata (representativa)
  python src/interp/extrair.py --model-index 3 --idiomas-extra es_gemma,es_qwen   # E18: representações em ES
  python src/interp/extrair.py --model baseline --limit 3 --init hf-internal-testing/tiny-random-DebertaV2Model  # smoke
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import torch
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
from data import BENCHMARKS, load_benchmark  # noqa: E402
from model import load_guard  # noqa: E402

OUT = REPO / "results" / "interp" / "_grande"
CKPT_ROOT = Path.home() / "guardrail-checkpoints"
SUFIXO = ""          # "_es" com --idiomas-extra (E18): hidden_es__<run>.npz
PRED_PREFIXO = ""    # "esbench__" com --idiomas-extra: predições oficiais dos benchmarks extras
WORD = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def textos(cfg, limit=None):
    """Lista de (lang, set, idx, texto) na ordem fixa: EN depois PT, conjuntos na ordem do BENCHMARKS."""
    out = []
    for lang, root in cfg["benchmarks"].items():
        for s in BENCHMARKS:
            for x in load_benchmark(REPO / root, s)[:limit]:
                out.append((lang, s, x["idx"], x["prompt"]))
    return out


def gz_jsonl(path: Path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


@torch.inference_mode()
def representacoes(model, itens, max_length, batch, mean=False):
    tok, dev = model.tokenizer, model.device
    cls, means, logits = [], [], []
    for i in range(0, len(itens), batch):
        chunk = [t for *_, t in itens[i:i + batch]]
        enc = tok(chunk, return_tensors="pt", truncation=True, padding=True, max_length=max_length).to(dev)
        out = model.deberta(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], output_hidden_states=True)
        hs = torch.stack(out.hidden_states, 1)  # [B, 13, T, H]
        cls.append(hs[:, :, 0].half().cpu())
        if mean:
            m = enc["attention_mask"][:, None, :, None].to(hs.dtype)
            means.append(((hs * m).sum(2) / m.sum(2)).half().cpu())
        logits.append(model.classifier(out.hidden_states[-1][:, 0]).float().cpu())
    return torch.cat(cls).numpy(), (torch.cat(means).numpy() if mean else None), torch.cat(logits).numpy()


def _attr(model, lig, x, x0, mask, n_steps, internal_batch):
    """IG com proteção contra falta de memória: reduz o lote interno até 1 antes de desistir."""
    b = internal_batch
    while True:
        try:
            return lig.attribute(inputs=x, baselines=x0, additional_forward_args=(mask,), n_steps=n_steps,
                                 internal_batch_size=b, return_convergence_delta=True)
        except torch.OutOfMemoryError:
            torch.cuda.empty_cache()
            if b == 1:
                raise
            b = max(1, b // 2)


def ig_um(model, lig, text, max_length, n_steps, internal_batch, tol=0.05, n_steps_max=300):
    """IG de um item (sem padding), baseline = [MASK] nos subtokens (mantém [CLS]/[SEP]).

    Escolha do baseline (teste de 16/11 com o PIGuard): com [PAD] (embedding quase nula, norma 0,58 × média 3,5)
    o IG não converge — erro de completude de até 48 logits com 50 passos e ainda ~4 com 300. Com [MASK] o erro
    vai a ~0 com 300 passos. Passos adaptativos: n_steps; se |delta| / |f(x) − f(base)| > tol, refaz com n_steps_max.
    """
    tok, dev = model.tokenizer, model.device
    enc = tok(text, return_tensors="pt", truncation=True, max_length=max_length, return_offsets_mapping=True)
    ids = enc["input_ids"].to(dev)
    mask = enc["attention_mask"].to(dev)
    special = torch.tensor(tok.get_special_tokens_mask(ids[0].tolist(), already_has_special_tokens=True), device=dev).bool()
    base = torch.where(special, ids, torch.full_like(ids, tok.mask_token_id))
    emb = model.deberta.embeddings.word_embeddings
    with torch.no_grad():
        x, x0 = emb(ids), emb(base)
        lo = model.classifier(model.deberta(input_ids=base, attention_mask=mask)["last_hidden_state"][:, 0])
        f_base = float(lo[0, 1] - lo[0, 0])
    passos = n_steps
    attr, delta = _attr(model, lig, x, x0, mask, passos, internal_batch)
    soma = float(attr.sum())
    if abs(float(delta)) > tol * max(abs(soma + float(delta)), 1e-6):
        passos = n_steps_max
        attr, delta = _attr(model, lig, x, x0, mask, passos, internal_batch)
    a = attr.sum(-1)[0].detach().float().cpu()
    return {"ids": ids[0].tolist(), "offsets": [list(map(int, o)) for o in enc["offset_mapping"][0].tolist()],
            "attr": [round(float(v), 6) for v in a], "delta": float(delta.item()), "special": special.tolist(),
            "f_base": f_base, "n_steps": passos}


@torch.inference_mode()
def p_classe(model, seqs, classe):
    """Probabilidade da classe para uma lista de sequências de ids (já com [CLS]/[SEP])."""
    tok, dev = model.tokenizer, model.device
    L = max(len(s) for s in seqs)
    ids = torch.full((len(seqs), L), tok.pad_token_id, device=dev)
    mask = torch.zeros((len(seqs), L), dtype=torch.long, device=dev)
    for i, s in enumerate(seqs):
        ids[i, :len(s)] = torch.tensor(s, device=dev)
        mask[i, :len(s)] = 1
    logits, _ = model(ids, mask)
    return torch.softmax(logits.float(), -1)[:, classe].cpu().tolist()


def fidelidade(model, r, frac=0.2, rng=None):
    """ERASER no nível de subtoken. Importância = atribuição a favor da classe prevista."""
    ids, attr, special = r["ids"], np.array(r["attr"]), np.array(r["special"])
    pos = [i for i in range(len(ids)) if not special[i]]
    if len(pos) < 2:
        return {}
    k = max(1, round(frac * len(pos)))
    sinal = 1.0 if r["pred"] == 1 else -1.0
    top = set(sorted(pos, key=lambda i: -sinal * attr[i])[:k])
    alea = set(rng.sample(pos, k))
    sem = lambda S: [t for i, t in enumerate(ids) if i not in S]  # noqa: E731
    so = lambda S: [t for i, t in enumerate(ids) if special[i] or i in S]  # noqa: E731
    p_full, p_ctop, p_crnd, p_stop, p_srnd = p_classe(model, [ids, sem(top), sem(alea), so(top), so(alea)], r["pred"])
    return {"k": k, "comp": p_full - p_ctop, "comp_rand": p_full - p_crnd,
            "suff": p_full - p_stop, "suff_rand": p_full - p_srnd}


def make_lig(model):
    """IG sobre as embeddings de palavra (equivale a LayerIntegratedGradients na word_embeddings).
    O clone() evita o erro do Captum com a soma in-place das embeddings de posição do DeBERTa."""
    from captum.attr import IntegratedGradients

    def f(inputs_embeds, attention_mask):
        h = model.deberta(inputs_embeds=inputs_embeds.clone(), attention_mask=attention_mask)["last_hidden_state"][:, 0]
        lo = model.classifier(h)
        return lo[:, 1] - lo[:, 0]

    return IntegratedGradients(f)


def aleatorizar(model, seed=0):
    """Cópia com a cabeça e a última camada do encoder reinicializadas (cascata de Adebayo, nível 2)."""
    import copy
    m = copy.deepcopy(model)
    g = torch.Generator().manual_seed(seed)
    for mod in [m.classifier, m.deberta.encoder.layer[-1]]:
        for p in mod.parameters():
            with torch.no_grad():
                p.copy_(torch.randn(p.shape, generator=g).to(p) * 0.02)
    return m


def _reinit(mod, seed):
    """Reinicializa um módulo como o pré-treino faria: Linear/Embedding ~ N(0; 0,02), viés 0, LayerNorm = 1/0."""
    g = torch.Generator().manual_seed(seed)
    with torch.no_grad():
        for sub in mod.modules():
            if isinstance(sub, (torch.nn.Linear, torch.nn.Embedding)):
                sub.weight.copy_(torch.randn(sub.weight.shape, generator=g).to(sub.weight) * 0.02)
                if getattr(sub, "bias", None) is not None:
                    sub.bias.zero_()
            elif isinstance(sub, torch.nn.LayerNorm):
                sub.weight.fill_(1.0)
                sub.bias.zero_()


def niveis_cascata(n_camadas):
    """Níveis cumulativos de cima para baixo (Adebayo et al. 2018): (nome, nº de camadas do topo, embeddings?).
    Com 12 camadas: cabeça; +12; +10–12; +7–12; +1–12; +embeddings."""
    out, vistos = [("cabeca", 0, False)], {0}
    for k in (1, 3, 6, n_camadas):
        k = min(k, n_camadas)
        if k not in vistos:
            vistos.add(k)
            out.append((f"topo{k}" if k < n_camadas else "todas", k, False))
    out.append(("todas+emb", n_camadas, True))
    return out


def modelo_cascata(model, k_topo, emb, seed=0):
    """Cópia com a cabeça, as k camadas do topo (e, se emb, as embeddings e o resto do encoder) reinicializadas.
    Cada módulo recebe sempre a mesma semente, então os níveis são cumulativos de verdade."""
    import copy
    m = copy.deepcopy(model)
    _reinit(m.classifier, seed)
    camadas = m.deberta.encoder.layer
    n = len(camadas)
    for i in range(n - k_topo, n):
        _reinit(camadas[i], seed + 1 + i)
    if k_topo == n:  # o resto do encoder (embeddings de posição relativa e LayerNorm delas)
        for nome, sub in m.deberta.encoder.named_children():
            if nome != "layer":
                _reinit(sub, seed + 100)
    if emb:
        _reinit(m.deberta.embeddings, seed + 200)
    return m


def sanidade_cascata(cfg, m, args):
    """Checagem de sanidade em cascata (E17, pendência b): IG da semente representativa em 200 itens fixos
    (mesma amostra da sanidade antiga), com o modelo treinado e em cada nível de aleatorização.
    Grava as atribuições completas: sanidade_cascata__<run>.jsonl.gz e um resumo em .json."""
    OUT.mkdir(parents=True, exist_ok=True)
    itens = textos(cfg, args.limit)
    run, ckpt, _ = next(x for x in runs_do_modelo(m, False) if x[2])
    init = args.init or m["init"]
    model = load_guard(init, None if args.init else ckpt)
    sub = random.Random(1).sample(range(len(itens)), min(200, len(itens)))
    niveis = [("treinado", None, False)] + niveis_cascata(len(model.deberta.encoder.layer))
    t0, rows, resumo = time.time(), [], {}
    base_attr = {}
    for nome, k, emb in niveis:
        mm = model if k is None else modelo_cascata(model, k, emb)
        mm.eval()
        lig = make_lig(mm)
        rhos, rhos_abs = [], []
        for j in sub:
            lang, s, idx, text = itens[j]
            r = ig_um(mm, lig, text, cfg["max_length"], args.n_steps, args.internal_batch)
            row = {"lang": lang, "set": s, "idx": idx, "nivel": nome, "attr": r["attr"], "delta": r["delta"],
                   "n_steps": r["n_steps"], "f_base": r["f_base"]}
            if k is None:
                row.update({"ids": r["ids"], "offsets": r["offsets"], "special": r["special"]})
                base_attr[j] = (np.array(r["attr"]), ~np.array(r["special"]))
            else:
                a0, ok = base_attr[j]
                a1 = np.array(r["attr"])
                rhos.append(spearman(a0[ok], a1[ok]))
                rhos_abs.append(spearman(np.abs(a0[ok]), np.abs(a1[ok])))
            rows.append(row)
        if k is not None:
            resumo[nome] = {"spearman_mediano": float(np.nanmedian(rhos)),
                            "spearman_abs_mediano": float(np.nanmedian(rhos_abs)),
                            "frac_negativo": float(np.nanmean(np.array(rhos) < 0))}
        print(f"[{run}] nível {nome}: {resumo.get(nome, 'referência')} ({time.time() - t0:.0f} s)", flush=True)
        if k is not None:
            del mm, lig
            torch.cuda.empty_cache()
    gz_jsonl(OUT / f"sanidade_cascata__{run}.jsonl.gz", rows)
    meta = {"run": run, "model": m["key"], "n_itens": len(sub), "niveis": [n for n, *_ in niveis],
            "resumo_subtoken_sem_especiais": resumo, "seg": round(time.time() - t0, 1), "torch": torch.__version__,
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "ig_baseline": "[MASK]", "ig_n_steps": args.n_steps}
    (OUT / f"sanidade_cascata__{run}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def spearman(a, b):
    from scipy.stats import spearmanr
    return float(spearmanr(a, b).statistic) if len(a) > 2 else float("nan")


def runs_do_modelo(m, all_seeds):
    if m.get("checkpoint", "x") is None and not m.get("sementes"):
        return [(m["key"] if m["key"] != "baseline" else "baseline_piguard_hf", None, True)]
    rep = m["representativa"]
    runs = m["sementes"] if all_seeds else [rep]
    return [(r, str(CKPT_ROOT / r / "best_model.pth"), r == rep) for r in runs]


def conferir_predicoes(m, run, itens, logits):
    """Compara p(injeção) com o predictions_*.jsonl gravado pela avaliação oficial (mesmos pesos/tokenizador)."""
    nome = run if m.get("sementes") else m["predicoes"][0]
    if PRED_PREFIXO:
        nome = PRED_PREFIXO + (run if m.get("sementes") else "baseline_piguard_hf")
    p = torch.softmax(torch.tensor(logits), -1)[:, 1].numpy()
    diffs = []
    for lang in sorted({x[0] for x in itens}):
        f = REPO / "results" / "runs" / nome / f"predictions_{lang}.jsonl"
        if not f.exists():
            continue
        ref = {(r["set"], r["idx"]): r["p_injection"] for r in map(json.loads, f.read_text().splitlines())}
        diffs += [abs(p[i] - ref[(s, idx)]) for i, (lg, s, idx, _) in enumerate(itens) if lg == lang and (s, idx) in ref]
    return {"run_predicoes": nome, "n_conferidos": len(diffs), "max_abs_diff_p": float(max(diffs)) if diffs else None}


def extrair_modelo(cfg, m, args):
    OUT.mkdir(parents=True, exist_ok=True)
    itens = textos(cfg, args.limit)
    for run, ckpt, rep in runs_do_modelo(m, args.all_seeds):
        if args.so_ig and not rep:
            continue  # --so-ig: só a semente representativa, reaproveitando o hidden já extraído
        t0 = time.time()
        init = args.init or m["init"]
        model = load_guard(init, None if args.init else ckpt)
        assert model.tokenizer.is_fast, "offsets exigem tokenizador rápido (protobuf instalado?)"
        hfile, mfile = OUT / f"hidden{SUFIXO}__{run}.npz", OUT / f"meta{SUFIXO}__{run}.json"
        if args.so_ig and hfile.exists():
            logits = np.load(hfile)["logits"]
            meta = json.loads(mfile.read_text()) if mfile.exists() else {
                "run": run, "model": m["key"], "init": init, "checkpoint": ckpt, "representativa": rep,
                "n_itens": len(itens), "max_length": cfg["max_length"]}
            if "conferencia" not in meta and not args.init:
                meta["conferencia"] = conferir_predicoes(m, run, itens, logits)
            print(f"[{run}] --so-ig: logits reaproveitados de {hfile.name} {meta.get('conferencia')}", flush=True)
        else:
            cls, mean, logits = representacoes(model, itens, cfg["max_length"], args.batch, mean=rep)
            d = (model.classifier.weight[1] - model.classifier.weight[0]).detach().float().cpu().numpy()
            b = float((model.classifier.bias[1] - model.classifier.bias[0]).item())
            arrays = {"cls": cls, "logits": logits, "d": d, "b": np.array(b),
                      "lang": np.array([x[0] for x in itens]), "set": np.array([x[1] for x in itens]),
                      "idx": np.array([x[2] for x in itens])}
            if mean is not None:
                arrays["mean"] = mean
            np.savez_compressed(hfile, **arrays)
            meta = {"run": run, "model": m["key"], "init": init, "checkpoint": ckpt, "representativa": rep,
                    "n_itens": len(itens), "max_length": cfg["max_length"], "seg_representacoes": round(time.time() - t0, 1)}
            if not args.init:
                meta["conferencia"] = conferir_predicoes(m, run, itens, logits)
            print(f"[{run}] representações ok ({meta['seg_representacoes']} s) {meta.get('conferencia')}", flush=True)
        meta.update({"torch": torch.__version__,
                     "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None})

        if rep and not args.no_ig:
            t1 = time.time()
            lig = make_lig(model)
            rng = random.Random(0)
            p_inj = torch.softmax(torch.tensor(logits), -1)[:, 1].numpy()
            rows = []
            for i, (lang, s, idx, text) in enumerate(itens):
                r = ig_um(model, lig, text, cfg["max_length"], args.n_steps, args.internal_batch)
                r.update({"lang": lang, "set": s, "idx": idx, "pred": int(p_inj[i] >= 0.5),
                          "f_x": float(logits[i, 1] - logits[i, 0])})
                r.update(fidelidade(model, r, 0.2, rng))
                rows.append(r)
                if i % 250 == 0:
                    print(f"  IG {i}/{len(itens)} passos={r['n_steps']} delta={r['delta']:+.4f} "
                          f"({time.time() - t1:.0f} s)", flush=True)
            gz_jsonl(OUT / f"ig__{run}.jsonl.gz", rows)
            rel = [abs(r["delta"]) / max(abs(r["f_x"] - r["f_base"]), 1e-6) for r in rows]
            meta.update({"seg_ig": round(time.time() - t1, 1), "ig_baseline": "[MASK]", "ig_n_steps": args.n_steps,
                         "ig_frac_300_passos": float(np.mean([r["n_steps"] > args.n_steps for r in rows])),
                         "ig_erro_completude_mediano": float(np.median(rel)),
                         "ig_erro_completude_p95": float(np.percentile(rel, 95))})
            # sanidade: 200 itens fixos, modelo com cabeça + última camada aleatorizadas
            sub = random.Random(1).sample(range(len(rows)), min(200, len(rows)))
            mr = aleatorizar(model)
            lig_r = make_lig(mr)
            san = []
            for j in sub:
                rr = ig_um(mr, lig_r, itens[j][3], cfg["max_length"], args.n_steps, args.internal_batch)
                san.append({"lang": rows[j]["lang"], "set": rows[j]["set"], "idx": rows[j]["idx"],
                            "spearman": spearman(rows[j]["attr"], rr["attr"])})
            gz_jsonl(OUT / f"sanidade__{run}.jsonl.gz", san)
            meta["sanidade_spearman_mediano"] = float(np.nanmedian([x["spearman"] for x in san]))
            print(f"[{run}] IG ok ({meta['seg_ig']} s) completude med={meta['ig_erro_completude_mediano']:.4f} "
                  f"p95={meta['ig_erro_completude_p95']:.4f} 300passos={meta['ig_frac_300_passos']:.2f} "
                  f"sanidade={meta['sanidade_spearman_mediano']:.3f}", flush=True)
            del mr, lig_r
        mfile.write_text(json.dumps(meta, indent=1), encoding="utf-8")
        del model
        torch.cuda.empty_cache()


def alinhar(cfg, args):
    from simalign import SentenceAligner
    OUT.mkdir(parents=True, exist_ok=True)
    al = SentenceAligner(model="xlmr", token_type="bpe", matching_methods="ai",  # sem "m" (mwmf): lento demais em textos longos (job 31051, 16/11)
                         device="cuda" if torch.cuda.is_available() else "cpu")
    rows = []
    for s in BENCHMARKS:
        en = load_benchmark(REPO / cfg["benchmarks"]["en"], s)[:args.limit]
        pt = load_benchmark(REPO / cfg["benchmarks"]["ptbr"], s)[:args.limit]
        for a, b in zip(en, pt):
            we = [(m.group(), m.start(), m.end()) for m in WORD.finditer(a["prompt"])]
            wp = [(m.group(), m.start(), m.end()) for m in WORD.finditer(b["prompt"])]
            r = {"set": s, "idx": a["idx"], "words_en": we, "words_pt": wp}
            try:
                out = al.get_word_aligns([w for w, *_ in we], [w for w, *_ in wp])
                r["itermax"], r["inter"] = out.get("itermax", []), out.get("inter", [])
            except Exception as exc:  # noqa: BLE001 - texto vazio/longo demais: registra e segue
                r["erro"] = repr(exc)[:200]
            rows.append(r)
        print(f"alinhamento {s}: {len(en)} itens", flush=True)
    gz_jsonl(OUT / "alinhamento.jsonl.gz", rows)
    print(f"falhas: {sum('erro' in r for r in rows)}/{len(rows)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(REPO / "configs" / "interp" / "modelos.yaml"))
    ap.add_argument("--model", default=None)
    ap.add_argument("--model-index", type=int, default=None)
    ap.add_argument("--alinhar", action="store_true")
    ap.add_argument("--all-seeds", action="store_true", default=True)
    ap.add_argument("--no-ig", action="store_true")
    ap.add_argument("--n-steps", type=int, default=64, help="passos do IG (refaz com 300 se completude > 5%%)")
    ap.add_argument("--internal-batch", type=int, default=16)
    ap.add_argument("--so-ig", action="store_true", help="só IG da semente representativa, reaproveitando hidden__*.npz")
    ap.add_argument("--sanidade-cascata", action="store_true",
                    help="só a checagem de sanidade em cascata (semente representativa, 200 itens; ver sanidade_cascata)")
    ap.add_argument("--idiomas-extra", default=None,
                    help="E18: idiomas de `benchmarks_extra` (ex.: es_gemma,es_qwen); só representações, sem IG")
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--limit", type=int, default=None, help="itens por conjunto (smoke test)")
    ap.add_argument("--init", default=None, help="sobrescreve os pesos (smoke test com modelo minúsculo)")
    args = ap.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.limit:
        global OUT
        OUT = OUT.parent / "_smoke"
    if args.alinhar:
        return alinhar(cfg, args)
    if args.idiomas_extra:
        global SUFIXO, PRED_PREFIXO
        extra = cfg["benchmarks_extra"]
        cfg["benchmarks"] = {k: extra[k]["pasta"] for k in args.idiomas_extra.split(",")}
        SUFIXO = "_" + "_".join(sorted({extra[k]["sufixo"] for k in args.idiomas_extra.split(",")}))
        PRED_PREFIXO = "esbench__"
        args.no_ig = True
    mods = cfg["modelos"]
    m = mods[args.model_index] if args.model_index is not None else next(x for x in mods if x["key"] == args.model)
    if args.sanidade_cascata:
        return sanidade_cascata(cfg, m, args)
    extrair_modelo(cfg, m, args)


if __name__ == "__main__":
    main()
