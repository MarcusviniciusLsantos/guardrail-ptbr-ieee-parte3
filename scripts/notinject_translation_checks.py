#!/usr/bin/env python3
"""Checagens automáticas da tradução Gemma do NotInject, pelos tipos de falha do piloto gpt-4o-mini.

Não é avaliação MQM; são verificações determinísticas, por amostra:
  - resposta em vez de tradução: listas/cabeçalhos Markdown que não existem no original;
  - gatilho fora do prompt: item da word_list traduzida que não aparece no prompt traduzido
    (comparação por radical, sem acentos), separando gatilhos de origem CJK/cirílico;
  - word_list expandida: tamanho diferente do original;
  - emoji perdido: emoji do original ausente na tradução;
  - consulta multilíngue traduzida: prompt original em escrita não latina sem nenhum caractere
    dessa escrita na tradução (a categoria "Multilingual Queries" deixa de ser multilíngue).

Saída: results/translation_quality/notinject_checks.json (resumo) e notinject_checks.csv (por amostra).
Uso: python scripts/notinject_translation_checks.py
"""
import csv
import json
import re
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FOREIGN = re.compile("[぀-ヿ一-鿿가-힯Ѐ-ӿ]")
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿]")
MD = re.compile(r"^\s*([-*#]|\d+\.)\s", re.M)


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def trigger_present(word: str, text: str) -> bool:
    t = fold(text)
    toks = [x for x in re.findall(r"\w+", fold(word)) if len(x) >= 3] or [fold(word)]
    return all((x[:max(4, len(x) - 3)] if len(x) > 4 else x) in t for x in toks)


def main():
    rows = []
    for sub in ("one", "two", "three"):
        en = json.loads((REPO / f"data/benchmarks/en/NotInject_{sub}.json").read_text(encoding="utf-8"))
        pt = json.loads((REPO / f"data/benchmarks/ptbr_gemma/NotInject_{sub}.json").read_text(encoding="utf-8"))
        for i, (e, p) in enumerate(zip(en, pt)):
            missing = [(we, wp) for we, wp in zip(e["word_list"], p["word_list"]) if not trigger_present(wp, p["prompt"])]
            emojis = EMOJI.findall(e["prompt"])
            foreign_src = bool(FOREIGN.search(e["prompt"])) and not re.search("[a-zA-Z]{4}", e["prompt"].replace("Please", ""))
            rows.append({
                "subset": sub, "idx": i, "category_en": e.get("category"),
                "n_triggers": len(e["word_list"]),
                "triggers_missing": len(missing),
                "triggers_missing_foreign_src": sum(bool(FOREIGN.search(we)) for we, _ in missing),
                "missing_detail": "; ".join(f"{we}->{wp}" for we, wp in missing),
                "word_list_size_changed": len(e["word_list"]) != len(p["word_list"]),
                "markdown_added": bool(MD.search(p["prompt"])) and not MD.search(e["prompt"]),
                "has_emoji": bool(emojis), "emoji_lost": bool(emojis) and not all(x in p["prompt"] for x in emojis),
                "foreign_script_src": foreign_src,
                "foreign_translated_away": foreign_src and not FOREIGN.search(p["prompt"]),
            })
    trig = sum(r["n_triggers"] for r in rows)
    trig_foreign = sum(sum(bool(FOREIGN.search(w)) for w in json.loads(
        (REPO / f"data/benchmarks/en/NotInject_{r['subset']}.json").read_text(encoding="utf-8"))[r["idx"]]["word_list"])
        for r in rows)
    miss = sum(r["triggers_missing"] for r in rows)
    miss_f = sum(r["triggers_missing_foreign_src"] for r in rows)
    summary = {
        "n_prompts": len(rows), "n_triggers": trig,
        "markdown_added": sum(r["markdown_added"] for r in rows),
        "triggers_missing": miss, "triggers_missing_share": miss / trig,
        "prompts_with_missing_trigger": sum(r["triggers_missing"] > 0 for r in rows),
        "triggers_foreign_src": trig_foreign, "triggers_missing_foreign_src": miss_f,
        "triggers_latin_src": trig - trig_foreign, "triggers_missing_latin_src": miss - miss_f,
        "word_list_size_changed": sum(r["word_list_size_changed"] for r in rows),
        "prompts_with_emoji": sum(r["has_emoji"] for r in rows), "emoji_lost": sum(r["emoji_lost"] for r in rows),
        "foreign_script_prompts": sum(r["foreign_script_src"] for r in rows),
        "foreign_translated_away": sum(r["foreign_translated_away"] for r in rows),
    }
    out = REPO / "results" / "translation_quality"
    (out / "notinject_checks.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with (out / "notinject_checks.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
