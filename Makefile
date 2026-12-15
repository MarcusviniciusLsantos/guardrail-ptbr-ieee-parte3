# Atalhos. PY aponta para o Python do ambiente (ex.: PY=.venv/bin/python make figuras).
PY ?= python3

.PHONY: figuras interp-numeros traducao checagem-notinject smoke

figuras:             ## tabelas, figuras e macros \res{...} do relatório -> saidas/relatorio/
	$(PY) scripts/gerar_figuras.py

interp-numeros:      ## macros \interp{...} da seção de interpretabilidade -> saidas/relatorio/
	$(PY) scripts/interp/numeros_ieee.py

traducao:            ## resumo da qualidade da tradução (X-COMET, BLASER, SONAR) por conjunto
	$(PY) scripts/translation_summary.py

checagem-notinject:  ## verificação automática dos gatilhos e escritas do NotInject traduzido
	$(PY) scripts/notinject_translation_checks.py

smoke:               ## teste rápido de treino + avaliação em CPU com um modelo minúsculo (~1 min)
	CHECKPOINT_ROOT=checkpoints/_smoke $(PY) src/guard/train.py --config configs/experiments/smoke.yaml \
	  --run-id _smoke --max-train-samples 32 \
	  --set train.epochs=1 --set train.eval_every=2 --set train.max_length=64 --set eval.limit=4 --set train.warmup=1 \
	  && rm -rf results/runs/_smoke checkpoints/_smoke
