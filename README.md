# Guardrail contra prompt injection em PT-BR — código do relatório IEEE (Parte 3)

Código, configurações e resultados usados no relatório *"Um guardrail contra prompt injection que também
entende português: fine-tuning multilíngue do PIGuard com dados traduzidos"*. Este repositório contém só
o que alimenta esse relatório: tradução dos dados, ajuste fino, avaliação, análise estatística e análise de
interpretabilidade.

Autor: Marcus Vinícius Lima Santos — Centro de Informática, UFPE.

## Resumo do experimento

1. **Tradução**: os dados de treino do PIGuard (76.735 exemplos) e os benchmarks WildGuard, BIPIA e
   NotInject foram traduzidos de EN para PT-BR com o Gemma 4 31B (vLLM). O código fica em marcadores antes da
   tradução, e o prompt usa delimitadores e exemplos para que o tradutor traduza o ataque sem executá-lo.
2. **Qualidade da tradução** sem referência: X-COMET, BLASER 2.0 e similaridade SONAR, além de uma
   verificação automática das palavras-gatilho e das escritas não latinas do NotInject.
3. **Ajuste fino** (DeBERTa-v3 + `Linear(768→2)` no `[CLS]`), num desenho fatorial 2×2:
   pesos iniciais (PIGuard × DeBERTa-v3-base) × dados (só PT-BR × EN + PT-BR), mais o controle FT-EN.

   | modelo | pesos iniciais | dados de treino | config |
   |---|---|---|---|
   | Baseline | PIGuard público | — | `configs/experiments/baseline_piguard_hf.yaml` |
   | FT-PT | PIGuard | PT-BR | `configs/experiments/ft_pt_gemma.yaml` |
   | FT-Mix | PIGuard | EN + PT-BR | `configs/experiments/ft_mix_gemma.yaml` |
   | Zero-PT | DeBERTa-v3-base | PT-BR | `configs/experiments/zero_pt_gemma.yaml` |
   | Zero-Mix | DeBERTa-v3-base | EN + PT-BR | `configs/experiments/zero_mix_gemma.yaml` |
   | FT-EN (controle) | PIGuard | EN | `configs/experiments/ft_en.yaml` |
   | Zero-EN (interpretabilidade) | DeBERTa-v3-base | EN | `configs/experiments/zero_en.yaml` |
   | FT-Mix-Qwen (interpretabilidade) | PIGuard | EN + PT-BR (tradução Qwen) | `configs/experiments/qwen/ft_mix_qwen.yaml` |

4. **Avaliação** nos três eixos do PIGuard (benignos: WildGuard; ataques: BIPIA text/code; over-defense:
   NotInject 1/2/3), em EN e PT-BR. Todos os modelos, inclusive o baseline, passam pelo mesmo avaliador
   (`src/guard/evaluate.py`, modo de avaliação e 256 tokens). Para comparar com o baseline, usamos o teste
   exato de McNemar e o intervalo de Wilson.
5. **Interpretabilidade**: decomposição exata da decisão sobre o `[CLS]`, sondas lineares e LEACE,
   Integrated Gradients com checagem de sanidade em cascata, atribuição por papel sintático (Stanza),
   controle em espanhol e o DeBERTa-v3-base sem cabeça de classificação. São 8 modelos × 3 sementes.

## Estrutura

```
src/guard/                treino (train.py), avaliação (evaluate.py), modelo, dados, métricas, proveniência
src/translation/          tradução EN→PT-BR (Gemma via vLLM) dos benchmarks e do treino
src/translation_quality/  X-COMET, BLASER, SONAR, chrF e projeção UMAP das traduções
src/interp/               extração de representações e atribuições (GPU): extrair.py, extrair_2b.py, deberta_base.py
src/guards/adapters.py    adaptadores usados pela extração da fase 2b
scripts/gerar_figuras.py  tabelas, figuras (pgfplots) e macros \res{modelo}{idioma}{métrica} do relatório
scripts/notinject_translation_checks.py  checagem dos gatilhos e das escritas do NotInject traduzido
scripts/translation_summary.py           resumo da qualidade da tradução por conjunto
scripts/valid_overlap.py                 sobreposição validação × teste (ameaças à validade)
scripts/interp/           análises locais (CPU) da interpretabilidade, fases 0 a 6 e E19; numeros_ieee.py gera \interp{...}
scripts/es/, scripts/qwen/  normalização das traduções para o espanhol e da tradução Qwen
configs/experiments/      uma config por modelo treinado
configs/report/relatorio.yaml  quais execuções alimentam cada modelo do relatório
configs/interp/modelos.yaml    modelos e sementes da análise de interpretabilidade
cluster/                  scripts Slurm usados no cluster Apuana (CIn-UFPE)
data/benchmarks/          benchmarks em EN, PT-BR (Gemma) e ES (Gemma e Qwen)
results/runs/<run_id>/    cada execução usada: config, métricas, predições por amostra, curvas, proveniência
results/translation_quality/  notas de tradução por amostra e resumos
results/interp/           CSVs/JSONs das análises de interpretabilidade
saidas/relatorio/         o que o relatório inclui (tabelas, figuras, numeros.tex, numeros_interp.tex)
```

## Como reproduzir

Ambiente (Python 3.11):

```bash
python -m venv .venv
.venv/bin/pip install -r requirements/guard.txt        # treino e avaliação
.venv/bin/pip install -r requirements/interp.txt       # análises e geração das tabelas
```

Regenerar as tabelas, figuras e números do relatório a partir dos resultados versionados (CPU, segundos):

```bash
make figuras PY=.venv/bin/python          # -> saidas/relatorio/ (tabelas, figuras, numeros.tex)
make interp-numeros PY=.venv/bin/python   # -> saidas/relatorio/numeros_interp.tex
```

Os arquivos de `saidas/relatorio/` que estão no git são exatamente os incluídos no relatório. Rodar os dois
comandos acima deve reproduzi-los sem diferença; só a data em `manifest.json` muda.

Teste rápido de treino e avaliação (CPU, cerca de 1 minuto, com modelo minúsculo e sem os dados de treino):

```bash
make smoke PY=.venv/bin/python
```

Treinar um modelo do relatório (GPU; precisa de `data/train/`, ver abaixo):

```bash
python src/guard/train.py --config configs/experiments/ft_pt_gemma.yaml --seed 42 --run-id ft_pt_gemma__s42
# no cluster: cluster/submit.sh --array=0-2 train configs/experiments/ft_pt_gemma.yaml   (sementes 42, 43, 44)
```

Avaliar um checkpoint:

```bash
python src/guard/evaluate.py --help
```

## O que não está no repositório

- **Conjuntos de treino** (`data/train/`, cerca de 45 MB cada variante): ficaram fora por tamanho. O SHA-256 de
  cada um está em `data/MANIFEST.csv`, e eles podem ser enviados à parte.
- **Checkpoints** (`*.pth`, 735 MB cada): ficaram no cluster.
- **Representações e atribuições brutas** da interpretabilidade (`results/interp/_grande/`, cerca de 3 GB): a
  lista, com SHA-256 e o comando que gera cada arquivo, está em `results/interp/LARGE_FILES.md`. Os scripts
  `scripts/interp/fase*.py` que dependem delas leem `_grande`; os CSVs que eles produziram estão em
  `results/interp/`.
- **Notas de tradução por amostra do treino** (`results/translation_quality/per_sample/train.jsonl.gz`,
  11 MB): os resumos estão em `results/translation_quality/`.

## Observações sobre as execuções

- FT-PT, FT-Mix e o baseline do relatório (`results/runs/legacy__*`) foram treinados com o código do
  repositório original do PIGuard. `src/guard/` é a adaptação desse código, com correções no avaliador. Zero-PT e Zero-Mix
  (`reeval__*`) são os mesmos checkpoints reavaliados com o avaliador atual. O relatório usa um único
  avaliador para todos os modelos.
- As execuções `*__s4{2,3,4}__j*` são as três sementes usadas na interpretabilidade.
- `legacy__ft_pt_gemma__j16730` e `legacy__ft_pt_gemma__j17661` são o mesmo treino repetido, usado na
  seção de variação entre execuções.
