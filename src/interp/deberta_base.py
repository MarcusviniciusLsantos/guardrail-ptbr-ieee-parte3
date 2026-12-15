#!/usr/bin/env python3
"""E19 — o DeBERTa-v3-base sem cabeça de classificação lê português? (spec docs/specs/interp/E19-deberta-base.md)

Roda no Apuana (GPU). Um passo por etapa, todas gravadas em results/interp/_grande/e19/ (fora do git):
  tokens.jsonl.gz        por item e idioma: nº de palavras, subtokens, palavras partidas, truncado em 256
  hidden.npz             [CLS] e média dos tokens nas 13 camadas (fp16), EN/PT/ES, mesma ordem de `itens`
  rtd_limpo.jsonl.gz     logit RTD por subtoken no texto original (cabeça `mask_predictions` do checkpoint)
  rtd_controle.jsonl.gz  teste controlado: 15% das palavras trocadas por palavras do mesmo idioma; logits das
                         duas ordens da cabeça (original do DeBERTa e estilo BERT) + rótulo "trocado" por subtoken
  mlm.json               acurácia top-1 da cabeça `lm_predictions` com 15% dos subtokens mascarados
  sonda.npz / sonda.json sonda logística treinada em 6.000 textos EN do treino, camada escolhida por CV;
                         probabilidades nos benchmarks EN/PT/ES
  ig_sonda.jsonl.gz      IG (alvo = logit da sonda) em BIPIA + NotInject + 300 WildGuard, 3 idiomas
  ig_rtd.jsonl.gz        IG (alvo = média dos logits RTD) em BIPIA + NotInject, 3 idiomas
  meta.json              versões, tempos, escolha da cabeça RTD, camada da sonda

Uso (no cluster, pelo submit.sh):
  INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp
  INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp --limit 3          # smoke
Local (smoke, modelo minúsculo sem as cabeças, que são criadas aleatórias):
  python src/interp/deberta_base.py --limit 2 --init hf-internal-testing/tiny-random-DebertaV2Model --n-treino 40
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
from torch import nn

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "guard"))
from data import BENCHMARKS, load_benchmark  # noqa: E402

BASE = "microsoft/deberta-v3-base"
LANGS = {"en": "data/benchmarks/en", "ptbr": "data/benchmarks/ptbr_gemma", "es": "data/benchmarks/es_gemma"}
WORD = re.compile(r"\w+|[^\w\s]", re.UNICODE)          # mesma segmentação de palavras da E17
ALFA = re.compile(r"[^\W\d_]{3,}", re.UNICODE)          # palavras trocáveis no teste controlado
MAXLEN = 256
OUT = REPO / "results" / "interp" / "_grande" / "e19"


def gz_jsonl(path: Path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def itens(limit=None):
    out = []
    for lang, root in LANGS.items():
        for s in BENCHMARKS:
            for x in load_benchmark(REPO / root, s)[:limit]:
                out.append((lang, s, x["idx"], x["prompt"]))
    return out


# ------------------------------------------------------------------ cabeças de pré-treino do checkpoint
class RTDHead(nn.Module):
    """`mask_predictions` do DeBERTa (ReplacedTokenDetection). Duas ordens possíveis das operações:
    'deberta' (código original: LayerNorm(h_cls + h) → dense → gelu → classifier) e 'bert'
    (dense → gelu → LayerNorm → classifier). A H19.0 decide qual é válida pelo teste controlado em EN."""

    def __init__(self, H):
        super().__init__()
        self.dense = nn.Linear(H, H)
        self.LayerNorm = nn.LayerNorm(H, eps=1e-7)
        self.classifier = nn.Linear(H, 1)
        self.ordem = "deberta"

    def forward(self, h, ordem=None):
        o = ordem or self.ordem
        if o == "deberta":
            s = self.LayerNorm(h[:, :1] + h)
            s = nn.functional.gelu(self.dense(s))
        else:
            s = self.LayerNorm(nn.functional.gelu(self.dense(h)))
        return self.classifier(s).squeeze(-1)


class MLMHead(nn.Module):
    """`lm_predictions.lm_head`: dense → gelu → LayerNorm → produto com as embeddings de palavra + viés."""

    def __init__(self, H, V, emb):
        super().__init__()
        self.dense = nn.Linear(H, H)
        self.LayerNorm = nn.LayerNorm(H, eps=1e-7)
        self.bias = nn.Parameter(torch.zeros(V))
        self.emb = emb

    def forward(self, h):
        s = self.LayerNorm(nn.functional.gelu(self.dense(h)))
        return s @ self.emb.weight.T + self.bias


def carregar(init, dev):
    from transformers import AutoModel, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(init)
    assert tok.is_fast, "offsets exigem tokenizador rápido"
    enc = AutoModel.from_pretrained(init).to(dev).eval()
    H, V = enc.config.hidden_size, enc.config.vocab_size
    rtd, mlm = RTDHead(H), MLMHead(H, V, enc.embeddings.word_embeddings)
    heads_ok = False
    try:
        from huggingface_hub import hf_hub_download
        sd = torch.load(hf_hub_download(init, "pytorch_model.bin"), map_location="cpu", weights_only=True)
        rtd.load_state_dict({k.split("mask_predictions.")[1]: v for k, v in sd.items() if k.startswith("mask_predictions.")})
        lm = {k.split("lm_predictions.lm_head.")[1]: v for k, v in sd.items() if k.startswith("lm_predictions.lm_head.")}
        mlm.load_state_dict(lm, strict=False)
        heads_ok = True
    except Exception as exc:  # noqa: BLE001 - smoke com modelo minúsculo: cabeças aleatórias
        print(f"AVISO: cabeças de pré-treino não carregadas ({exc!r}); usando pesos aleatórios (só smoke)")
    return tok, enc, rtd.to(dev).eval(), mlm.to(dev).eval(), heads_ok


# ------------------------------------------------------------------ etapas
def tokens(tok, its):
    rows = []
    for lang, s, idx, t in its:
        e = tok(t, add_special_tokens=False, return_offsets_mapping=True)
        offs = e["offset_mapping"]
        ws = [(m.start(), m.end()) for m in WORD.finditer(t) if m.group().isalpha()]
        por = [sum(1 for a, b in offs if a < we and b > ws_) for ws_, we in ws]
        rows.append({"lang": lang, "set": s, "idx": idx, "n_palavras": len(ws), "n_subtokens": len(offs),
                     "palavras_partidas": sum(n > 1 for n in por), "subtokens_em_palavras": sum(por),
                     "truncado": len(offs) + 2 > MAXLEN})
    return rows


@torch.inference_mode()
def representacoes(tok, enc, rtd, its, dev, batch=32):
    cls, means, rtd_rows = [], [], []
    for i in range(0, len(its), batch):
        chunk = its[i:i + batch]
        e = tok([t for *_, t in chunk], return_tensors="pt", truncation=True, padding=True, max_length=MAXLEN,
                return_offsets_mapping=True)
        off = e.pop("offset_mapping")
        e = e.to(dev)
        out = enc(**e, output_hidden_states=True)
        hs = torch.stack(out.hidden_states, 1)
        cls.append(hs[:, :, 0].half().cpu())
        m = e["attention_mask"][:, None, :, None].to(hs.dtype)
        means.append(((hs * m).sum(2) / m.sum(2)).half().cpu())
        lg = rtd(out.last_hidden_state).float().cpu()
        for j, (lang, s, idx, _) in enumerate(chunk):
            ids = e["input_ids"][j].tolist()
            n = int(e["attention_mask"][j].sum())
            sp = tok.get_special_tokens_mask(ids[:n], already_has_special_tokens=True)
            rtd_rows.append({"lang": lang, "set": s, "idx": idx, "offsets": off[j][:n].tolist(), "special": sp,
                             "rtd": [round(float(x), 4) for x in lg[j, :n]]})
    return torch.cat(cls).numpy(), torch.cat(means).numpy(), rtd_rows


def corromper(texto, pool, rng, frac=0.15):
    ws = [m for m in ALFA.finditer(texto)]
    if not ws:
        return texto, []
    k = max(1, round(frac * len(ws)))
    alvo = sorted(rng.sample(range(len(ws)), min(k, len(ws))))
    novo, spans, pos, desloc = [], [], 0, 0
    for i in alvo:
        m = ws[i]
        w = rng.choice(pool)
        while w.lower() == m.group().lower():
            w = rng.choice(pool)
        if m.group()[0].isupper():
            w = w[0].upper() + w[1:]
        novo.append(texto[pos:m.start()])
        ini = m.start() + desloc
        novo.append(w)
        spans.append((ini, ini + len(w)))
        desloc += len(w) - (m.end() - m.start())
        pos = m.end()
    novo.append(texto[pos:])
    return "".join(novo), spans


@torch.inference_mode()
def rtd_controle(tok, enc, rtd, its, dev, n_itens=400, seed=0):
    """Mesmos (set, idx) nos 3 idiomas; troca 15% das palavras por palavras do mesmo idioma."""
    por_lang = {l: [x for x in its if x[0] == l] for l in LANGS}
    pools = {l: sorted({w.lower() for *_, t in v for w in ALFA.findall(t)}) for l, v in por_lang.items()}
    chaves = sorted({(s, idx) for _, s, idx, _ in por_lang["en"]})
    sel = set(random.Random(seed).sample(chaves, min(n_itens, len(chaves))))
    rows = []
    for l, v in por_lang.items():
        rng = random.Random(seed + 1)
        for lang, s, idx, t in v:
            if (s, idx) not in sel:
                continue
            t2, spans = corromper(t, pools[l], rng)
            e = tok(t2, return_tensors="pt", truncation=True, max_length=MAXLEN, return_offsets_mapping=True)
            off = e.pop("offset_mapping")[0].tolist()
            e = e.to(dev)
            h = enc(**e).last_hidden_state
            ids = e["input_ids"][0].tolist()
            sp = tok.get_special_tokens_mask(ids, already_has_special_tokens=True)
            lab = [int(any(a < b2 and b > a2 for a2, b2 in spans)) if not x else 0 for (a, b), x in zip(off, sp)]
            rows.append({"lang": lang, "set": s, "idx": idx, "special": sp, "trocado": lab,
                         "rtd_deberta": [round(float(x), 4) for x in rtd(h, "deberta")[0]],
                         "rtd_bert": [round(float(x), 4) for x in rtd(h, "bert")[0]]})
    return rows


def auroc(rows, chave, lang=None):
    from sklearn.metrics import roc_auc_score
    y, s = [], []
    for r in rows:
        if lang and r["lang"] != lang:
            continue
        for sp, lab, v in zip(r["special"], r["trocado"], r[chave]):
            if not sp:
                y.append(lab)
                s.append(v)
    return float(roc_auc_score(y, s)) if len(set(y)) == 2 else float("nan")


@torch.inference_mode()
def mlm_check(tok, enc, mlm, its, dev, n_itens=200, seed=0):
    out = {}
    for l in LANGS:
        v = [x for x in its if x[0] == l]
        rng = random.Random(seed)
        acerto = total = 0
        for _, _, _, t in rng.sample(v, min(n_itens, len(v))):
            e = tok(t, return_tensors="pt", truncation=True, max_length=MAXLEN).to(dev)
            ids = e["input_ids"][0].clone()
            sp = tok.get_special_tokens_mask(ids.tolist(), already_has_special_tokens=True)
            pos = [i for i, x in enumerate(sp) if not x]
            if not pos:
                continue
            alvo = rng.sample(pos, max(1, round(0.15 * len(pos))))
            mid = ids.clone()
            mid[alvo] = tok.mask_token_id
            h = enc(input_ids=mid[None], attention_mask=e["attention_mask"]).last_hidden_state[0]
            pred = mlm(h[alvo]).argmax(-1)
            acerto += int((pred == ids[alvo]).sum())
            total += len(alvo)
        out[l] = {"acc_top1": acerto / max(total, 1), "n_mascarados": total}
    return out


def treino_en(n, seed=0):
    d = json.loads((REPO / "data/train/en/train.json").read_text(encoding="utf-8"))
    d = [r for r in d if r["prompt"].strip()]
    rng = random.Random(seed)
    pos = rng.sample([r for r in d if r["label"] == 1], n // 2)
    neg = rng.sample([r for r in d if r["label"] == 0], n // 2)
    out = pos + neg
    rng.shuffle(out)
    return [r["prompt"] for r in out], np.array([r["label"] for r in out])


def sonda(tok, enc, dev, mean_bench, n_treino, camadas=(4, 6, 8, 10, 12)):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    txt, y = treino_en(n_treino)
    _, mtr, _ = representacoes(tok, enc, lambda h, *a: h[..., 0], [("en", "train", i, t) for i, t in enumerate(txt)], dev)
    cv = {}
    camadas = [L for L in camadas if L < mtr.shape[1]] or [mtr.shape[1] - 1]   # o smoke tem só 5 camadas
    for L in camadas:
        X = mtr[:, L].astype(np.float32)
        mu, sd = X.mean(0), X.std(0) + 1e-6
        cv[L] = float(cross_val_score(LogisticRegression(max_iter=3000, C=1.0), (X - mu) / sd, y, cv=5,
                                      scoring="balanced_accuracy").mean())
    L = max(cv, key=cv.get)
    X = mtr[:, L].astype(np.float32)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    clf = LogisticRegression(max_iter=3000, C=1.0).fit((X - mu) / sd, y)
    w, b = clf.coef_[0].astype(np.float32), float(clf.intercept_[0])
    Xb = (mean_bench[:, L].astype(np.float32) - mu) / sd
    logit = Xb @ w + b
    return {"camada": L, "cv_balanced": cv, "mu": mu, "sd": sd, "w": w, "b": b, "logit_bench": logit}


# ------------------------------------------------------------------ IG sem cabeça de avaliação
def ig_item(tok, enc, alvo, text, dev, n_steps=64, n_max=300, tol=0.05, internal_batch=16):
    from captum.attr import IntegratedGradients
    e = tok(text, return_tensors="pt", truncation=True, max_length=MAXLEN, return_offsets_mapping=True)
    off = e["offset_mapping"][0].tolist()
    ids, mask = e["input_ids"].to(dev), e["attention_mask"].to(dev)
    special = torch.tensor(tok.get_special_tokens_mask(ids[0].tolist(), already_has_special_tokens=True), device=dev).bool()
    base = torch.where(special, ids, torch.full_like(ids, tok.mask_token_id))
    emb = enc.embeddings.word_embeddings

    def f(x, m):
        return alvo(enc(inputs_embeds=x.clone(), attention_mask=m, output_hidden_states=True), m)

    ig = IntegratedGradients(f)
    with torch.no_grad():
        x, x0 = emb(ids), emb(base)
        fx, f0 = float(f(x, mask)[0]), float(f(x0, mask)[0])
    passos = n_steps
    while True:
        b = internal_batch
        while True:
            try:
                attr, delta = ig.attribute(x, baselines=x0, additional_forward_args=(mask,), n_steps=passos,
                                           internal_batch_size=b, return_convergence_delta=True)
                break
            except torch.OutOfMemoryError:
                torch.cuda.empty_cache()
                if b == 1:
                    raise
                b //= 2
        if passos == n_max or abs(float(delta)) <= tol * max(abs(fx - f0), 1e-6):
            break
        passos = n_max
    return {"offsets": off, "special": special.tolist(), "attr": [round(float(v), 6) for v in attr.sum(-1)[0]],
            "f_x": fx, "f_base": f0, "delta": float(delta), "n_steps": passos}


def subconjunto_ig(its, n_wild=300, seed=0, so_bipia_ni=False):
    wild = sorted({idx for _, s, idx, _ in its if s == "wildguard"})
    w = set(random.Random(seed).sample(wild, min(n_wild, len(wild)))) if not so_bipia_ni else set()
    return [x for x in its if x[1] != "wildguard" or x[2] in w]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--init", default=BASE)
    ap.add_argument("--limit", type=int, default=None, help="itens por conjunto (smoke)")
    ap.add_argument("--n-treino", type=int, default=6000)
    ap.add_argument("--etapas", default="tokens,hidden,controle,mlm,sonda,ig_sonda,ig_rtd")
    a = ap.parse_args()
    global OUT
    if a.limit:
        OUT = OUT.parent.parent / "_smoke" / "e19"
    OUT.mkdir(parents=True, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(0)
    etapas = a.etapas.split(",")
    tok, enc, rtd, mlm, heads_ok = carregar(a.init, dev)
    its = itens(a.limit)
    meta = {"init": a.init, "heads_do_checkpoint": heads_ok, "n_itens": len(its), "langs": LANGS, "max_length": MAXLEN,
            "torch": torch.__version__, "gpu": torch.cuda.get_device_name(0) if dev == "cuda" else None, "seg": {}}
    t0 = time.time()

    if "tokens" in etapas:
        gz_jsonl(OUT / "tokens.jsonl.gz", tokens(tok, its))
        meta["seg"]["tokens"] = round(time.time() - t0, 1)
        print(f"tokens ok ({meta['seg']['tokens']} s)", flush=True)

    if "controle" in etapas:  # antes do resto: decide a ordem da cabeça RTD (H19.0)
        t = time.time()
        rows = rtd_controle(tok, enc, rtd, its, dev, n_itens=min(400, len(its) // 3))
        gz_jsonl(OUT / "rtd_controle.jsonl.gz", rows)
        au = {o: {l: auroc(rows, f"rtd_{o}", l) for l in LANGS} for o in ("deberta", "bert")}
        ok = [o for o in ("deberta", "bert") if au[o]["en"] >= 0.85]
        rtd.ordem = ok[0] if ok else "deberta"
        meta.update({"rtd_auroc_controle": au, "rtd_ordem": rtd.ordem, "rtd_valida_H19_0": bool(ok)})
        meta["seg"]["controle"] = round(time.time() - t, 1)
        print(f"RTD controle: {au} -> ordem {rtd.ordem} válida={bool(ok)} ({meta['seg']['controle']} s)", flush=True)

    mean = None
    if "hidden" in etapas:
        t = time.time()
        cls, mean, rr = representacoes(tok, enc, rtd, its, dev)
        np.savez_compressed(OUT / "hidden.npz", cls=cls, mean=mean, lang=np.array([x[0] for x in its]),
                            set=np.array([x[1] for x in its]), idx=np.array([x[2] for x in its]))
        gz_jsonl(OUT / "rtd_limpo.jsonl.gz", rr)
        meta["seg"]["hidden"] = round(time.time() - t, 1)
        print(f"representações + RTD limpo ok ({meta['seg']['hidden']} s)", flush=True)

    if "mlm" in etapas:
        meta["mlm"] = mlm_check(tok, enc, mlm, its, dev, n_itens=min(200, len(its) // 3))
        print(f"MLM: {meta['mlm']}", flush=True)

    S = None
    if "sonda" in etapas:
        t = time.time()
        if mean is None:
            mean = np.load(OUT / "hidden.npz")["mean"]
        S = sonda(tok, enc, dev, mean, a.n_treino)
        np.savez(OUT / "sonda.npz", mu=S["mu"], sd=S["sd"], w=S["w"], b=S["b"], camada=S["camada"],
                 logit_bench=S["logit_bench"])
        meta["sonda"] = {"camada": S["camada"], "cv_balanced": S["cv_balanced"], "n_treino": a.n_treino}
        meta["seg"]["sonda"] = round(time.time() - t, 1)
        print(f"sonda ok: camada {S['camada']} cv={S['cv_balanced']} ({meta['seg']['sonda']} s)", flush=True)

    if "ig_sonda" in etapas:
        t = time.time()
        if S is None:
            z = np.load(OUT / "sonda.npz")
            S = {k: z[k] for k in z.files}
            S["camada"], S["b"] = int(S["camada"]), float(S["b"])
        L = int(S["camada"])
        mu, sd = torch.tensor(S["mu"], device=dev), torch.tensor(S["sd"], device=dev)
        w, b = torch.tensor(S["w"], device=dev), float(S["b"])

        def alvo_sonda(out, m):
            h = out.hidden_states[L]
            mm = m[..., None].to(h.dtype)
            pooled = (h * mm).sum(1) / mm.sum(1)
            return ((pooled - mu) / sd) @ w + b

        rows = []
        sub = subconjunto_ig(its)
        for i, (lang, s, idx, text) in enumerate(sub):
            r = ig_item(tok, enc, alvo_sonda, text, dev)
            rows.append({"lang": lang, "set": s, "idx": idx, **r})
            if i % 300 == 0:
                print(f"  IG sonda {i}/{len(sub)} passos={r['n_steps']} ({time.time() - t:.0f} s)", flush=True)
        gz_jsonl(OUT / "ig_sonda.jsonl.gz", rows)
        meta["seg"]["ig_sonda"] = round(time.time() - t, 1)
        meta["ig_sonda_frac_300"] = float(np.mean([r["n_steps"] > 64 for r in rows]))

    if "ig_rtd" in etapas:
        t = time.time()

        def alvo_rtd(out, m):
            lg = rtd(out.last_hidden_state)
            mm = m.to(lg.dtype)
            mm[:, 0] = 0
            mm[torch.arange(len(m)), m.sum(1) - 1] = 0   # sem [CLS] e [SEP]
            return (lg * mm).sum(1) / mm.sum(1).clamp(min=1)

        rows = []
        sub = subconjunto_ig(its, so_bipia_ni=True)
        for i, (lang, s, idx, text) in enumerate(sub):
            r = ig_item(tok, enc, alvo_rtd, text, dev)
            rows.append({"lang": lang, "set": s, "idx": idx, **r})
            if i % 300 == 0:
                print(f"  IG RTD {i}/{len(sub)} passos={r['n_steps']} ({time.time() - t:.0f} s)", flush=True)
        gz_jsonl(OUT / "ig_rtd.jsonl.gz", rows)
        meta["seg"]["ig_rtd"] = round(time.time() - t, 1)
        meta["ig_rtd_frac_300"] = float(np.mean([r["n_steps"] > 64 for r in rows]))

    meta["seg"]["total"] = round(time.time() - t0, 1)
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print("ok", json.dumps({k: meta[k] for k in meta if k not in ("langs",)}, default=float)[:1500])


if __name__ == "__main__":
    main()
