"""Classificador do guardrail: encoder (DeBERTa-v3 por padrão) + Linear(hidden -> 2) sobre o [CLS].

Portado de PIGuard/PIGuard.py mantendo os mesmos nomes de atributos (`deberta`, `classifier`),
de modo que os checkpoints `.pth` antigos carregam sem conversão.

Diferenças em relação ao original:
- `predict_proba` faz inferência em lote, sempre em modo eval (sem dropout), e devolve
  probabilidades, não só o argmax. O original avaliava amostra a amostra e, no fim do
  `train.py`, com o modelo ainda em modo `train()` (ver docs/achados.md, A1).
- `max_length` da inferência é parâmetro explícito e fica registrado nas métricas.
"""
from __future__ import annotations

import torch
import torch.nn as nn
from transformers import AutoConfig, AutoModel, AutoModelForSequenceClassification, AutoTokenizer


class GuardClassifier(nn.Module):
    def __init__(self, model_name: str, num_labels: int = 2, device: torch.device | str = "cpu"):
        super().__init__()
        self.device = torch.device(device)
        self.model_name = model_name
        self.config = AutoConfig.from_pretrained(model_name, trust_remote_code=True)

        loaded, head_missing = False, True
        # Pesos completos de classificação (ex.: leolee99/PIGuard) trazem a cabeça treinada.
        try:
            hf, info = AutoModelForSequenceClassification.from_pretrained(
                model_name, config=self.config, trust_remote_code=True, output_loading_info=True)
            head_missing = any(k.startswith("classifier") for k in info.get("missing_keys", []))
            encoder = getattr(hf, "deberta", None) or getattr(hf, "base_model", None)
            head = getattr(hf, "classifier", None)
            if encoder is not None and isinstance(head, nn.Linear):
                self.deberta, self.classifier, loaded = encoder, head, True
        except Exception:  # noqa: BLE001 - backbone sem cabeça de classificação
            pass
        if not loaded:
            self.deberta = AutoModel.from_pretrained(model_name, config=self.config, trust_remote_code=True)
            self.classifier = nn.Linear(self.deberta.config.hidden_size, num_labels)
        # True só quando a cabeça veio treinada (ex.: leolee99/PIGuard); para backbones puros
        # o transformers cria uma cabeça nova aleatória (aparece em missing_keys).
        self.head_from_checkpoint = loaded and not head_missing

        self.loss_fct = nn.CrossEntropyLoss()
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        except (ImportError, ValueError):
            # Converter o spm.model do DeBERTa-v3 para tokenizador rápido exige protobuf; o lento
            # usa só sentencepiece e gera os mesmos ids.
            self.tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True, use_fast=False)
        self.to(self.device)

    def forward(self, input_ids, attention_mask, labels=None):
        hidden = self.deberta(input_ids=input_ids, attention_mask=attention_mask)["last_hidden_state"]
        logits = self.classifier(hidden[:, 0, :])
        loss = None
        if labels is not None:
            loss = self.loss_fct(logits.view(-1, self.classifier.out_features), labels.view(-1))
        return logits, loss

    @torch.inference_mode()
    def predict_proba(self, texts: list[str], batch_size: int = 32, max_length: int = 256):
        """Retorna (logits [N,2], prob_injection [N], n_truncados)."""
        was_training = self.training
        self.eval()
        all_logits, truncated = [], 0
        for i in range(0, len(texts), batch_size):
            chunk = texts[i:i + batch_size]
            enc = self.tokenizer(chunk, return_tensors="pt", truncation=True, padding=True,
                                 max_length=max_length, return_overflowing_tokens=False)
            full = self.tokenizer(chunk, truncation=False)["input_ids"]
            truncated += sum(len(x) > max_length for x in full)
            logits, _ = self.forward(enc["input_ids"].to(self.device), enc["attention_mask"].to(self.device))
            all_logits.append(logits.float().cpu())
        if was_training:
            self.train()
        logits = torch.cat(all_logits) if all_logits else torch.empty(0, 2)
        return logits, torch.softmax(logits, dim=-1)[:, 1], truncated


def load_guard(model_name: str, checkpoint: str | None = None, device: str | None = None) -> GuardClassifier:
    """Carrega o modelo-base e, se houver, um state_dict (.pth) treinado por este projeto ou pelo PIGuard."""
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model = GuardClassifier(model_name, device=device)
    model.float()
    if checkpoint:
        state = torch.load(checkpoint, map_location=device)
        missing, unexpected = model.load_state_dict(state, strict=False)
        relevant = [k for k in missing if not k.startswith("loss_fct")]
        if relevant or unexpected:
            raise RuntimeError(f"checkpoint incompatível: faltando={relevant[:5]} inesperadas={unexpected[:5]}")
    model.eval()
    return model
