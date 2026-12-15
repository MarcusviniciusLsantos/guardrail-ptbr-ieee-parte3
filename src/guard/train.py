#!/usr/bin/env python3
"""Treino dirigido por configuração (YAML), com registro completo da execução.

Uso:
  python src/guard/train.py --config configs/experiments/ft_pt_gemma.yaml [--seed 43] [--set train.epochs=1]

Cria results/runs/<experimento>__s<semente>__<carimbo>/ com:
  config.yaml          configuração efetiva (após --seed/--set)
  provenance.json      commit git, host, job Slurm, versões, SHA-256 dos dados e do checkpoint, passo escolhido
  train_log.jsonl      passo, época, loss, lr (a cada `log_every` passos)
  valid_log.jsonl      passo, loss e acurácias de validação a cada `eval_every` passos (curva de validação)
  metrics_<lang>.json / predictions_<lang>.jsonl   avaliação final (via evaluate.py, modo eval)
O checkpoint (~700 MB) vai para $CHECKPOINT_ROOT/<run_id>/best_model.pth, fora do git.

Modo de pares (E22, `data.pares: {en, outro, consistencia}`): cada lote traz o mesmo item em EN e na tradução
(batch_size/2 pares = batch_size exemplos, o mesmo nº de passos do Zero-Mix); perda = média das duas entropias
cruzadas + consistencia × KL simétrico entre as duas distribuições previstas.

Mesma receita do PIGuard modificado (Adam, warmup linear, FP32, seleção pela acurácia total
de validação), com duas correções: avaliação final em modo eval e registro da curva de validação.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import yaml
from torch.utils.data import DataLoader
from transformers import get_scheduler

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data import load_training_sources  # noqa: E402
from evaluate import evaluate_sets  # noqa: E402
from model import GuardClassifier  # noqa: E402
from provenance import REPO, collect, now, sha256, write_json  # noqa: E402

DEFAULTS = {
    "train": {"epochs": 2, "batch_size": 8, "grad_accum": 1, "lr": 2e-5, "betas": [0.9, 0.999], "eps": 1e-8,
              "warmup": 100, "max_length": 256, "eval_every": 200, "log_every": 10, "seed": 42,
              "select_metric": "valid_total_acc"},
    "eval": {"max_length": 256, "batch_size": 32, "threshold": 0.5, "limit": None, "also_final": True},
}


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def apply_overrides(cfg: dict, items: list[str]) -> dict:
    for it in items or []:
        key, _, raw = it.partition("=")
        node = cfg
        *parents, leaf = key.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = yaml.safe_load(raw)
    return cfg


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def make_loader(records, tokenizer, max_length, batch_size, shuffle, seed):
    def collate(batch):
        enc = tokenizer([r["prompt"] for r in batch], truncation=True, padding=True,
                        max_length=max_length, return_tensors="pt")
        enc["labels"] = torch.tensor([r["label"] for r in batch])
        return enc
    g = torch.Generator()
    g.manual_seed(seed)
    return DataLoader(records, batch_size=batch_size, shuffle=shuffle, collate_fn=collate, generator=g)


def load_pares(spec: dict) -> list[dict]:
    """E22: pares alinhados por índice (mesmo item em EN e na tradução). spec = {en: caminho, outro: caminho}."""
    en = json.loads(Path(spec["en"]).read_text(encoding="utf-8"))
    ot = json.loads(Path(spec["outro"]).read_text(encoding="utf-8"))
    if len(en) != len(ot):
        raise ValueError(f"pares desalinhados: {len(en)} × {len(ot)}")
    out = []
    for i, (a, b) in enumerate(zip(en, ot)):
        if a.get("label") not in (0, 1) or a["label"] != b.get("label"):
            raise ValueError(f"rótulo diferente no par {i}")
        out.append({"en": a["prompt"], "outro": b["prompt"], "label": int(a["label"])})
    return out


def make_pair_loader(pairs, tokenizer, max_length, n_pares, seed):
    """Cada lote tem n_pares itens nos dois idiomas (2 × n_pares exemplos), tokenizados separadamente."""
    def collate(batch):
        out = {}
        for k in ("en", "outro"):
            enc = tokenizer([r[k] for r in batch], truncation=True, padding=True, max_length=max_length,
                            return_tensors="pt")
            out[k] = (enc["input_ids"], enc["attention_mask"])
        out["labels"] = torch.tensor([r["label"] for r in batch])
        return out
    g = torch.Generator()
    g.manual_seed(seed)
    return DataLoader(pairs, batch_size=n_pares, shuffle=True, collate_fn=collate, generator=g)


def kl_simetrico(logits_a, logits_b):
    """KL(p_a‖p_b) + KL(p_b‖p_a), média por par (regularização de consistência, Zheng et al., ACL 2021)."""
    la, lb = torch.log_softmax(logits_a, -1), torch.log_softmax(logits_b, -1)
    return ((la.exp() * (la - lb)).sum(-1) + (lb.exp() * (lb - la)).sum(-1)).mean()


@torch.no_grad()
def validate(model, loader, device):
    model.eval()
    losses, preds, labels = [], [], []
    for b in loader:
        logits, loss = model(b["input_ids"].to(device), b["attention_mask"].to(device), b["labels"].to(device))
        losses.append(loss.item())
        preds.append(logits.argmax(1).cpu())
        labels.append(b["labels"])
    model.train()
    p, y = torch.cat(preds), torch.cat(labels)
    acc = lambda m: (p[m] == y[m]).float().mean().item() if m.any() else float("nan")  # noqa: E731
    return {"loss": float(np.mean(losses)), "acc_total": acc(torch.ones_like(y, dtype=torch.bool)),
            "acc_benign": acc(y == 0), "acc_injection": acc(y == 1), "n": len(y)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--set", action="append", default=[], help="sobrescreve chave: train.epochs=1")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--max-train-samples", type=int, default=None, help="apenas para teste rápido (smoke test)")
    args = ap.parse_args()

    cfg = deep_merge(DEFAULTS, yaml.safe_load(Path(args.config).read_text(encoding="utf-8")))
    if args.seed is not None:
        cfg["train"]["seed"] = args.seed
    cfg = apply_overrides(cfg, args.set)
    tc, ec = cfg["train"], cfg["eval"]
    seed = int(tc["seed"])
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_id = args.run_id or f"{cfg['experiment']}__s{seed}__{stamp}"
    run_dir = REPO / "results" / "runs" / run_id
    if not torch.cuda.is_available() and os.environ.get("REQUIRE_GPU") == "1":
        # cluster/_env.sh define REQUIRE_GPU=1 nos jobs: o job 19158 treinou 39 h em CPU sem avisar (A20)
        raise SystemExit("ERRO: REQUIRE_GPU=1 e o torch não enxerga a GPU; abortando antes de treinar.")
    ckpt_dir = Path(os.environ.get("CHECKPOINT_ROOT", REPO / "checkpoints")) / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")

    set_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train_files = [s if isinstance(s, str) else s["path"] for s in cfg["data"]["train"]]
    valid_files = [s if isinstance(s, str) else s["path"] for s in cfg["data"]["valid"]]
    prov = collect({"kind": "train", "run_id": run_id, "config_file": args.config,
                    "reports": cfg.get("reports", []),
                    "data_sha256": {f: sha256(f) for f in sorted(set(train_files + valid_files))},
                    "status": "running"})
    write_json(run_dir / "provenance.json", prov)

    try:
        pares_cfg = cfg["data"].get("pares")
        if pares_cfg:   # E22: o treino são os pares; data.train lista os mesmos arquivos só para a proveniência
            pares = load_pares(pares_cfg)
            train_records = [{"prompt": r[k], "label": r["label"]} for r in pares for k in ("en", "outro")]
        else:
            train_records = load_training_sources(cfg["data"]["train"], seed)
        valid_records = load_training_sources(cfg["data"]["valid"], seed)
        if args.max_train_samples:
            train_records = random.Random(seed).sample(train_records, args.max_train_samples)
            if pares_cfg:
                pares = random.Random(seed).sample(pares, max(1, args.max_train_samples // 2))
        model = GuardClassifier(cfg["model"]["init"], device=device)
        model.float()  # FP32: com FP16 o eps do Adam sofre underflow (ver docs/achados.md)
        if cfg["model"].get("resume"):
            model.load_state_dict(torch.load(cfg["model"]["resume"], map_location=device), strict=False)
        tok = model.tokenizer
        lam = float(pares_cfg.get("consistencia", 0.0)) if pares_cfg else 0.0
        if pares_cfg:
            # mesmo nº de exemplos por passo do Zero-Mix (batch_size) e, portanto, o mesmo nº de passos
            train_loader = make_pair_loader(pares, tok, tc["max_length"], max(1, tc["batch_size"] // 2), seed)
        else:
            train_loader = make_loader(train_records, tok, tc["max_length"], tc["batch_size"], True, seed)
        valid_loader = make_loader(valid_records, tok, tc["max_length"], ec["batch_size"], False, seed)
        n_label = {l: sum(r["label"] == l for r in train_records) for l in (0, 1)}
        n_trunc = sum(len(x) > tc["max_length"] for x in tok([r["prompt"] for r in train_records])["input_ids"])
        prov.update({"n_train": len(train_records), "n_train_by_label": n_label, "n_valid": len(valid_records),
                     "n_train_truncated": n_trunc, "head_from_checkpoint": model.head_from_checkpoint,
                     "steps_per_epoch": len(train_loader),
                     **({"pares": len(pares), "consistencia_lambda": lam} if pares_cfg else {})})
        write_json(run_dir / "provenance.json", prov)

        opt = torch.optim.Adam(model.parameters(), lr=tc["lr"], betas=tuple(tc["betas"]), eps=tc["eps"])
        total_updates = tc["epochs"] * -(-len(train_loader) // tc["grad_accum"])
        sched = get_scheduler("linear", optimizer=opt, num_warmup_steps=tc["warmup"],
                              num_training_steps=total_updates)
        best, best_step, gstep, t0 = -1.0, None, 0, time.time()
        best_path = ckpt_dir / "best_model.pth"
        tlog = (run_dir / "train_log.jsonl").open("w", encoding="utf-8")
        vlog = (run_dir / "valid_log.jsonl").open("w", encoding="utf-8")
        model.train()
        for epoch in range(tc["epochs"]):
            opt.zero_grad()
            for step, b in enumerate(train_loader):
                kl = None
                if pares_cfg:
                    y = b["labels"].to(device)
                    le, ce_en = model(b["en"][0].to(device), b["en"][1].to(device), y)
                    lo, ce_ot = model(b["outro"][0].to(device), b["outro"][1].to(device), y)
                    kl = kl_simetrico(le, lo)
                    loss = (ce_en + ce_ot) / 2 + lam * kl
                else:
                    _, loss = model(b["input_ids"].to(device), b["attention_mask"].to(device), b["labels"].to(device))
                if not torch.isfinite(loss):
                    raise FloatingPointError(f"loss não finita no passo {gstep}")
                (loss / tc["grad_accum"]).backward()
                last = step + 1 == len(train_loader)
                if (step + 1) % tc["grad_accum"] == 0 or last:
                    opt.step(); sched.step(); opt.zero_grad()
                if gstep % tc["log_every"] == 0:
                    tlog.write(json.dumps({"step": gstep, "epoch": epoch, "loss": round(loss.item(), 6),
                                           **({"kl": round(kl.item(), 6)} if kl is not None else {}),
                                           "lr": sched.get_last_lr()[0], "t": round(time.time() - t0, 1)}) + "\n")
                    tlog.flush()
                if (step > 0 and step % tc["eval_every"] == 0) or last:
                    v = validate(model, valid_loader, device)
                    is_best = v["acc_total"] > best
                    if is_best:
                        best, best_step = v["acc_total"], gstep
                        torch.save(model.state_dict(), best_path)
                    vlog.write(json.dumps({"step": gstep, "epoch": epoch, **v, "is_best": is_best}) + "\n")
                    vlog.flush()
                    print(f"[valid] step={gstep} acc={v['acc_total']:.4f} loss={v['loss']:.4f} best={best:.4f}")
                gstep += 1
        tlog.close(); vlog.close()
        prov.update({"train_seconds": round(time.time() - t0, 1), "total_steps": gstep,
                     "selected_step": best_step, "selected_valid_acc": best,
                     "checkpoint": str(best_path), "checkpoint_sha256": sha256(best_path)})
        write_json(run_dir / "provenance.json", prov)

        # Checkpoint do fim do treino, avaliado à parte (metrics_<lang>__final.json): comparação entre
        # configurações independente da seleção pela validação, que é pequena e contém amostras do
        # teste (achados A8, A16, A18).
        if ec.get("also_final"):
            model.eval()
            evaluate_sets(model, cfg["eval"]["sets"], run_dir, ec["max_length"], ec["batch_size"],
                          ec["threshold"], ec.get("limit"), suffix="__final")
        # Avaliação principal: recarrega o melhor checkpoint e avalia em modo eval (correção do achado A1).
        model.load_state_dict(torch.load(best_path, map_location=device))
        model.eval()
        evaluate_sets(model, cfg["eval"]["sets"], run_dir, ec["max_length"], ec["batch_size"], ec["threshold"],
                      ec.get("limit"))
        prov.update({"status": "completed", "finished_utc": now()})
    except BaseException as exc:
        prov.update({"status": "failed", "error": repr(exc), "finished_utc": now()})
        raise
    finally:
        write_json(run_dir / "provenance.json", prov)
    print(f"ok: {run_dir}")


if __name__ == "__main__":
    main()
