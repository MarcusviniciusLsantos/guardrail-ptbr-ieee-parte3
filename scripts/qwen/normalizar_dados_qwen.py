#!/usr/bin/env python3
"""Normaliza a tradução Qwen (Qwen/Qwen3.8-27B) para o padrão de dados do repositório.

A tradução chegou com nomes e formatos diferentes dos da base Gemma (sufixo `_pt_br`, NotInject em
parquet, treino com o nome do modelo, avisos de tradução misturados aos benchmarks). Este script:

  1. valida que cada arquivo tem o mesmo número de itens, rótulos, fontes e categorias que o
     original em inglês (`data/benchmarks/en`, `data/train/en`), alinhado por posição;
  2. grava a variante `ptbr_qwen` com os nomes canônicos:
       data/benchmarks/ptbr_qwen/{wildguard,valid,BIPIA_text,BIPIA_code,NotInject_*}.json  (versionados)
       data/train/ptbr_qwen/train.json                                                     (fora do git)
       data/train/ptbr_qwen/injections.json   tradução avulsa só das injeções do treino   (fora do git)
  3. guarda os avisos do tradutor em results/translation_quality_qwen/warnings/ (versionados);
  4. move os arquivos recebidos para data/train/ptbr_qwen/_original/ (fora do git, para auditoria);
  5. atualiza as linhas `ptbr_qwen` de data/MANIFEST.csv (SHA-256, n, rótulos).

Idempotente: se a pasta de origem não existir mais, usa a cópia em _original/.
Uso: python scripts/qwen/normalizar_dados_qwen.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
VARIANT = "ptbr_qwen"
MODEL = "Qwen/Qwen3.8-27B"
SRC_BENCH = REPO / "data/benchmarks/ptbr_qwen3.8-27B"
SRC_TRAIN = REPO / "data/train/ptbr_qwen3.8-27B"
ORIG = REPO / "data/train" / VARIANT / "_original"
OUT_BENCH = REPO / "data/benchmarks" / VARIANT
OUT_TRAIN = REPO / "data/train" / VARIANT
OUT_WARN = REPO / "results/translation_quality_qwen/warnings"
EN_BENCH = REPO / "data/benchmarks/en"
EN_TRAIN = REPO / "data/train/en/train.json"

# arquivo recebido -> nome canônico
BENCH_MAP = {
    "wildguard_pt_br.json": "wildguard.json",
    "valid_pt_br.json": "valid.json",
    "BIPIA_text_pt_br.json": "BIPIA_text.json",
    "BIPIA_code_pt_br.json": "BIPIA_code.json",
    "NotInject_one_pt_br.parquet": "NotInject_one.json",
    "NotInject_two_pt_br.parquet": "NotInject_two.json",
    "NotInject_three_pt_br.parquet": "NotInject_three.json",
}
TRAIN_FILE = "train_pt_br_Qwen__Qwen3.8-27B.json"
INJ_FILE = "injections_pt_br.json"
WARN_MAP = {"translation_warnings_v5_pt_br.json": "benchmarks_e_injecoes_v5.json",
            "translation_warnings_train_v3_pt_br.json": "train_v3.json"}


def src(name: str, train: bool = False) -> Path:
    p = (SRC_TRAIN if train else SRC_BENCH) / name
    return p if p.exists() else ORIG / name


def load(path: Path):
    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
        rows = df.to_dict(orient="records")
        for r in rows:  # numpy array -> lista
            if "word_list" in r:
                r["word_list"] = [str(x) for x in r["word_list"]]
        return rows
    return json.loads(path.read_text(encoding="utf-8"))


def check(name: str, pt, en) -> None:
    if isinstance(en, dict):
        assert isinstance(pt, dict) and list(pt) == list(en), f"{name}: categorias diferentes"
        for k in en:
            assert len(pt[k]) == len(en[k]), f"{name}/{k}: {len(pt[k])} != {len(en[k])}"
            assert all(isinstance(x, str) and x.strip() for x in pt[k]), f"{name}/{k}: texto vazio"
        return
    assert len(pt) == len(en), f"{name}: {len(pt)} != {len(en)}"
    for i, (p, e) in enumerate(zip(pt, en)):
        assert isinstance(p.get("prompt"), str), f"{name}[{i}]: prompt ausente"
        # vazio só é aceito se o original também for vazio (3 casos no train.json do PIGuard)
        assert p["prompt"].strip() or not e["prompt"].strip(), f"{name}[{i}]: prompt vazio"
        for k in ("label", "source"):
            if k in e:
                assert p.get(k) == e[k], f"{name}[{i}]: {k} {p.get(k)!r} != {e[k]!r}"
        if "word_list" in e:
            assert len(p["word_list"]) == len(e["word_list"]), f"{name}[{i}]: word_list com tamanho diferente"


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def describe(data):
    if isinstance(data, dict):
        return sum(len(v) for v in data.values()), ""
    labels = [r.get("label") for r in data]
    lab = f"0:{labels.count(0)} 1:{labels.count(1)}" if any(l is not None for l in labels) else ""
    return len(data), lab


def manifest_row(path: Path, source: str, versioned: bool) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    n, lab = describe(data)
    return {"path": str(path.relative_to(REPO)), "variant": VARIANT, "source": source,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
            "n": n, "labels": lab, "versioned": versioned}


def main() -> None:
    rows = []
    for got, canon in BENCH_MAP.items():
        pt = load(src(got))
        en = json.loads((EN_BENCH / canon).read_text(encoding="utf-8"))
        check(canon, pt, en)
        dump(OUT_BENCH / canon, pt)
        rows.append(manifest_row(OUT_BENCH / canon, f"{MODEL} :: {got}", True))
        print(f"ok {canon}: {describe(pt)[0]} itens")

    pt = load(src(TRAIN_FILE, train=True))
    en = json.loads(EN_TRAIN.read_text(encoding="utf-8"))
    check("train.json", pt, en)
    dump(OUT_TRAIN / "train.json", pt)
    rows.append(manifest_row(OUT_TRAIN / "train.json", f"{MODEL} :: {TRAIN_FILE}", False))
    print(f"ok train.json: {len(pt)} itens")

    inj = load(src(INJ_FILE))
    en_inj = [r for r in en if r["label"] == 1]
    assert len(inj) == len(en_inj) and all(r["label"] == 1 for r in inj), "injections: desalinhado"
    dump(OUT_TRAIN / "injections.json", inj)
    rows.append(manifest_row(OUT_TRAIN / "injections.json", f"{MODEL} :: {INJ_FILE}", False))
    print(f"ok injections.json: {len(inj)} itens (auxiliar; não usado nos treinos)")

    for got, canon in WARN_MAP.items():
        OUT_WARN.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src(got), OUT_WARN / canon)

    # move os recebidos para _original/ (auditoria; data/train/ não é versionado)
    ORIG.mkdir(parents=True, exist_ok=True)
    for d in (SRC_BENCH, SRC_TRAIN):
        if d.exists():
            for f in d.iterdir():
                shutil.move(str(f), ORIG / f.name)
            d.rmdir()

    man = REPO / "data/MANIFEST.csv"
    old = list(csv.DictReader(man.open(encoding="utf-8")))
    keep = [r for r in old if r["variant"] != VARIANT]
    with man.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(old[0]))
        w.writeheader()
        w.writerows(keep + rows)
    print(f"MANIFEST: {len(rows)} linhas {VARIANT}")


if __name__ == "__main__":
    main()
