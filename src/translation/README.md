# Tradução EN → PT-BR (congelado)

Scripts que geraram a tradução Gemma (`data/*/ptbr_gemma/`), mantidos como estavam para
rastreabilidade. Equivalências com o repositório `pi-cesar`, onde foram executados:

| aqui | pi-cesar |
|---|---|
| `translate_benchmarks.py` | `PIGuard/scripts/translate_v6.py` |
| `translate_train.py` | `PIGuard/scripts/translate_train_v3.py` |

**Atenção**: os caminhos padrão assumem o layout do `pi-cesar` (`Data/PIGuard/Original/...`).
Para rodar aqui, passe entrada e saída explicitamente (ex.: `translate_train.py --input ... --output ...`;
ver `--help`). Os jobs Slurm correspondentes estão em `cluster/translation/` e também vêm do
layout antigo (chamam `scripts/translate.py` e `scripts/inventory_dataset.py`, que estão no
`pi-cesar`). Uma nova rodada de tradução deve começar adaptando esses caminhos.
