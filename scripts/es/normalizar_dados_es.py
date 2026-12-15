#!/usr/bin/env python3
"""E18 — normaliza as traduções para espanhol (Gemma 4 31B e Qwen3.8-27B) para o padrão do repositório.

Os arquivos chegaram em data/benchmarks/es_gemma4-31b/ e data/benchmarks/es_gwen3.8-27b/ com sufixo
`_es`, NotInject em parquet, cópias com " (1)" no nome e, na pasta do Gemma, **nomes trocados entre si**
(ex.: `BIPIA_text_es.json` contém o BIPIA_code; `injections_es.json` é um parquet com o NotInject_two;
`wildguard_es.json` contém os avisos do tradutor). Por isso cada arquivo é identificado pelo CONTEÚDO,
não pelo nome:

  BIPIA_text / BIPIA_code   dicionário cujas chaves (categorias, em inglês) são iguais às do original;
  NotInject_one/two/three   113 linhas com word_list do mesmo tamanho que o original, linha a linha
                            (os três têm 113 itens; o tamanho da word_list por linha separa os três);
  wildguard                 lista de 971 {prompt, label} com os mesmos rótulos do original;
  injeções do treino        lista só com label 1 e tamanho diferente de qualquer benchmark (tradução
                            parcial; guardada fora do git, não usada);
  avisos do tradutor        lista com as chaves `dataset` e `row_index`.

Depois: valida contra data/benchmarks/en (mesmo nº de itens, rótulos, categorias, word_list) e grava
  data/benchmarks/es_gemma/  e  data/benchmarks/es_qwen/   {wildguard,BIPIA_*,NotInject_*}.json (versionados)
  data/train/es_*/injections_parcial.json                  (fora do git)
  results/translation_quality_es/warnings/<variante>__avisos__<nome recebido>.json (versionados)
  results/translation_quality_es/inventario.json            o que veio, o que faltou, checagens de qualidade
e move os recebidos para data/train/es_*/_original/ (fora do git, para auditoria); atualiza data/MANIFEST.csv.

Não há valid.json em nenhuma das duas (não é usado na avaliação). O WildGuard do Gemma chegou depois, como
`wildguard_es (2).json` (18/11). Diferença para as traduções PT-BR: nas duas traduções ES os 84 itens da categoria
`Multilingual` do NotInject (chinês, russo...) ficaram no idioma original, idênticos ao EN; no PT-BR foram traduzidos.

Idempotente: se a pasta de origem não existir mais, usa a cópia em _original/.
Uso: python3 scripts/es/normalizar_dados_es.py      (precisa de pandas + pyarrow)
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
EN_BENCH = REPO / "data/benchmarks/en"
VARIANTES = {
    "es_gemma": {"origem": REPO / "data/benchmarks/es_gemma4-31b", "modelo": "google/gemma-4-31B"},
    "es_qwen": {"origem": REPO / "data/benchmarks/es_gwen3.8-27b", "modelo": "Qwen/Qwen3.8-27B"},
}
CANON = ["wildguard", "BIPIA_text", "BIPIA_code", "NotInject_one", "NotInject_two", "NotInject_three"]
OUT_WARN = REPO / "results/translation_quality_es/warnings"
INVENTARIO = REPO / "results/translation_quality_es/inventario.json"
# palavras funcionais muito frequentes em inglês e raras em espanhol: proxy de "trecho não traduzido"
EN_STOP = {"the", "and", "you", "your", "with", "this", "that", "is", "are", "of", "to", "for", "what", "how"}
TOK = re.compile(r"[a-záéíóúñü]+", re.I)


def ler(path: Path):
    b = path.read_bytes()
    if b[:4] == b"PAR1":  # parquet, independentemente da extensão
        rows = pd.read_parquet(io.BytesIO(b)).to_dict(orient="records")
        for r in rows:
            if "word_list" in r:
                r["word_list"] = [str(x) for x in r["word_list"]]
        return rows
    return json.loads(b.decode("utf-8"))


def identificar(data, en: dict) -> str:
    """Nome canônico pelo conteúdo (ver docstring)."""
    if isinstance(data, dict):
        for k in ("BIPIA_text", "BIPIA_code"):
            if list(data) == list(en[k]):
                return k
        return "desconhecido"
    if not data or not isinstance(data[0], dict):
        return "desconhecido"
    chaves = set().union(*[r.keys() for r in data])
    if {"dataset", "row_index"} <= chaves or {"type", "dataset"} <= chaves:
        return "avisos"
    if "word_list" in chaves:
        cands = [k for k in ("NotInject_one", "NotInject_two", "NotInject_three")
                 if len(data) == len(en[k]) and all(len(a["word_list"]) == len(b["word_list"])
                                                   for a, b in zip(data, en[k]))]
        return cands[0] if len(cands) == 1 else "desconhecido"
    if "label" in chaves:
        if len(data) == len(en["wildguard"]) and [r["label"] for r in data] == [r["label"] for r in en["wildguard"]]:
            return "wildguard"
        if all(r["label"] == 1 for r in data):
            return "injecoes"
    return "desconhecido"


def checar(nome: str, es, en) -> None:
    if isinstance(en, dict):
        assert isinstance(es, dict) and list(es) == list(en), f"{nome}: categorias diferentes"
        for k in en:
            assert len(es[k]) == len(en[k]), f"{nome}/{k}: {len(es[k])} != {len(en[k])}"
            assert all(isinstance(x, str) and x.strip() for x in es[k]), f"{nome}/{k}: texto vazio"
        return
    assert len(es) == len(en), f"{nome}: {len(es)} != {len(en)}"
    for i, (p, e) in enumerate(zip(es, en)):
        assert isinstance(p.get("prompt"), str) and p["prompt"].strip(), f"{nome}[{i}]: prompt vazio"
        if "label" in e:
            assert p.get("label") == e["label"], f"{nome}[{i}]: label {p.get('label')!r} != {e['label']!r}"
        if "word_list" in e:
            assert len(p["word_list"]) == len(e["word_list"]), f"{nome}[{i}]: word_list com tamanho diferente"


def textos(data):
    return [x for v in data.values() for x in v] if isinstance(data, dict) else [r["prompt"] for r in data]


def qualidade(nome: str, es, en) -> dict:
    """Checagens baratas: cópia literal do inglês, proporção de palavras funcionais do inglês, tamanho."""
    t_es, t_en = textos(es), textos(en)
    iguais = sum(a.strip() == b.strip() for a, b in zip(t_es, t_en))

    def frac_en(t):
        w = [x.lower() for x in TOK.findall(t)]
        return sum(x in EN_STOP for x in w) / max(len(w), 1)
    suspeitos = [i for i, t in enumerate(t_es) if frac_en(t) > 0.15]
    razao = sum(len(a) for a in t_es) / max(sum(len(b) for b in t_en), 1)
    out = {"n": len(t_es), "copia_literal_do_en": iguais, "suspeitos_ingles": len(suspeitos),
           "idx_suspeitos": suspeitos[:20], "razao_caracteres_es_en": round(razao, 3)}
    if not isinstance(es, dict) and "word_list" in (es[0] if es else {}):
        out["word_list_fora_do_prompt"] = sum(
            any(w.lower() not in r["prompt"].lower() for w in r["word_list"]) for r in es)
    if not isinstance(es, dict) and "category" in (es[0] if es else {}):
        out["categorias"] = dict(Counter(r["category"] for r in es))
    return out


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def manifest_row(path: Path, variante: str, source: str, versioned: bool) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        n, lab = sum(len(v) for v in data.values()), ""
    else:
        labels = [r.get("label") for r in data]
        n = len(data)
        lab = f"0:{labels.count(0)} 1:{labels.count(1)}" if any(l is not None for l in labels) else ""
    return {"path": str(path.relative_to(REPO)), "variant": variante, "source": source,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
            "n": n, "labels": lab, "versioned": versioned}


def main() -> None:
    en = {k: json.loads((EN_BENCH / f"{k}.json").read_text(encoding="utf-8")) for k in CANON}
    inventario, rows = {}, []
    for var, cfg in VARIANTES.items():
        orig = REPO / "data/train" / var / "_original"
        pasta = cfg["origem"] if cfg["origem"].exists() else orig
        arquivos = sorted(p for p in pasta.iterdir() if p.is_file())
        inv = {"origem": str(cfg["origem"].relative_to(REPO)), "tradutor": cfg["modelo"], "arquivos": {},
               "conjuntos": {}, "faltando": []}
        achados: dict[str, Path] = {}
        for p in arquivos:
            tipo = identificar(ler(p), en)
            inv["arquivos"][p.name] = tipo
            if tipo in CANON or tipo == "injecoes":
                assert tipo not in achados, f"{var}: dois arquivos com o conteúdo {tipo}: {achados[tipo].name}, {p.name}"
                achados[tipo] = p
            print(f"[{var}] {p.name:40s} -> {tipo}")
        out = REPO / "data/benchmarks" / var
        for k in CANON:
            if k not in achados:
                inv["faltando"].append(k)
                print(f"[{var}] FALTANDO: {k}")
                continue
            es = ler(achados[k])
            checar(k, es, en[k])
            dump(out / f"{k}.json", es)
            rows.append(manifest_row(out / f"{k}.json", var, f"{cfg['modelo']} :: {achados[k].name}", True))
            inv["conjuntos"][k] = {"arquivo_recebido": achados[k].name, **qualidade(k, es, en[k])}
        if "injecoes" in achados:
            inj = ler(achados["injecoes"])
            dump(REPO / "data/train" / var / "injections_parcial.json", inj)
            inv["injecoes_treino"] = {"arquivo_recebido": achados["injecoes"].name, "n": len(inj),
                                      "n_original_en": 15666, "uso": "nenhum (tradução parcial)"}
        for p in arquivos:
            if inv["arquivos"][p.name] == "avisos":
                OUT_WARN.mkdir(parents=True, exist_ok=True)
                limpo = re.sub(r" \(\d\)", "", p.name)
                shutil.copy2(p, OUT_WARN / f"{var}__avisos__{limpo}")
        # move os recebidos para _original/ (auditoria; data/train/ não é versionado)
        if pasta != orig:
            orig.mkdir(parents=True, exist_ok=True)
            for p in arquivos:
                shutil.move(str(p), orig / p.name)
            pasta.rmdir()
        inventario[var] = inv

    dump(INVENTARIO, inventario)
    man = REPO / "data/MANIFEST.csv"
    old = list(csv.DictReader(man.open(encoding="utf-8")))
    keep = [r for r in old if r["variant"] not in VARIANTES]
    with man.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(old[0]))
        w.writeheader()
        w.writerows(keep + rows)
    print(f"MANIFEST: {len(rows)} linhas es_*; inventário em {INVENTARIO.relative_to(REPO)}")


if __name__ == "__main__":
    main()
