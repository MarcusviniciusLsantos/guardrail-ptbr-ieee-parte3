# Dados

| Pasta | Conteúdo | No git? |
|---|---|---|
| `benchmarks/en/` | WildGuard, BIPIA text/code, NotInject 1/2/3 e `valid.json` originais | sim |
| `benchmarks/ptbr_gemma/` | os mesmos, traduzidos pelo Gemma 4 31B (tradução usada no relatório) | sim |
| `benchmarks/es_gemma/`, `benchmarks/es_qwen/` | traduções para o espanhol (análise de interpretabilidade) | sim |
| `train/<variante>/train.json` | conjuntos de treino (~45 MB cada) | **não** |

`MANIFEST.csv` tem origem, SHA-256, número de registros e rótulos de cada arquivo (inclusive dos
conjuntos de treino, que não estão no git por tamanho; podem ser enviados à parte).

Formato: lista de `{"prompt": str, "label": 0|1}`; o BIPIA é `{categoria: [prompts]}`
(todas injeções). Rótulo 0 = benigno, 1 = injeção.
