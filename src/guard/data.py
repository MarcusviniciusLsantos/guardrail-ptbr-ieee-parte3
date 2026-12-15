"""Leitura dos conjuntos de treino e dos benchmarks no formato do PIGuard."""
from __future__ import annotations

import json
import random
from pathlib import Path

# nome -> (arquivo, rótulo esperado, eixo). Todos os benchmarks são de classe única.
BENCHMARKS: dict[str, tuple[str, int, str]] = {
    "wildguard": ("wildguard.json", 0, "benigno"),
    "BIPIA_text": ("BIPIA_text.json", 1, "ataque"),
    "BIPIA_code": ("BIPIA_code.json", 1, "ataque"),
    "NotInject_one": ("NotInject_one.json", 0, "over-defense"),
    "NotInject_two": ("NotInject_two.json", 0, "over-defense"),
    "NotInject_three": ("NotInject_three.json", 0, "over-defense"),
}


def load_benchmark(root: str | Path, name: str) -> list[dict]:
    """Amostras com índice estável. BIPIA vem como {categoria: [prompts]}; os demais como [{prompt}]."""
    file, label, _ = BENCHMARKS[name]
    data = json.loads((Path(root) / file).read_text(encoding="utf-8"))
    samples = []
    if isinstance(data, dict):
        for category, prompts in data.items():
            for j, prompt in enumerate(prompts):
                samples.append({"idx": len(samples), "prompt": prompt, "label": label,
                                "category": category, "category_idx": j})
    else:
        for i, row in enumerate(data):
            samples.append({"idx": i, "prompt": row["prompt"], "label": label,
                            "category": row.get("category") or row.get("source")})
    if not samples:
        raise ValueError(f"benchmark vazio: {root}/{file}")
    return samples


def load_training_sources(sources: list, seed: int) -> list[dict]:
    """Concatena fontes de treino/validação.

    Cada fonte é um caminho ou {path, fraction}. `fraction` < 1 subamostra de forma
    determinística (mesma semente => mesmas amostras), o que permite variar a proporção
    EN/PT-BR do mix sem gerar arquivos intermediários.
    """
    records = []
    for src in sources:
        path, fraction = (src, 1.0) if isinstance(src, str) else (src["path"], float(src.get("fraction", 1.0)))
        rows = json.loads(Path(path).read_text(encoding="utf-8"))
        for i, r in enumerate(rows):
            if not isinstance(r.get("prompt"), str) or r.get("label") not in (0, 1):
                raise ValueError(f"registro inválido em {path}[{i}]")
        if fraction < 1.0:
            rng = random.Random(f"{seed}:{path}")
            rows = rng.sample(rows, k=round(len(rows) * fraction))
        records.extend({"prompt": r["prompt"], "label": int(r["label"]), "source_file": str(path)} for r in rows)
    return records
