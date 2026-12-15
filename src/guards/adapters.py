"""Adaptadores para guards de terceiros com a mesma interface dos nossos modelos.

Cada adaptador implementa `predict_proba(texts, batch_size, max_length) -> (logits[N,2], p_injection[N], n_truncados)`,
de modo que `src/guard/evaluate.py:evaluate_sets` funciona sem mudanças (mesmas métricas, predições por
amostra, IC de Wilson e AUROC do relatório principal).
"""
from __future__ import annotations

import re
from pathlib import Path

import torch


def _device():
    return "cuda" if torch.cuda.is_available() else "cpu"


SPECIAL = ("bos_token", "eos_token", "unk_token", "sep_token", "pad_token", "cls_token", "mask_token")


def load_tokenizer(hf_id: str, token: str | None = None, **kwargs):
    """AutoTokenizer, com fallback para modelos salvos com transformers 5.x.

    O transformers 5 grava `"tokenizer_class": "TokenizersBackend"` no tokenizer_config.json, classe
    que não existe no 4.57.1 do requirements/guards.txt (achado A27: NeuralTrust e wolf-defender).
    O tokenizer.json (formato da biblioteca tokenizers) é o mesmo nas duas versões, então montamos
    um PreTrainedTokenizerFast a partir dele, com os tokens especiais do tokenizer_config.json.
    """
    from transformers import AutoTokenizer
    try:
        return AutoTokenizer.from_pretrained(hf_id, token=token, trust_remote_code=True, **kwargs)
    except ValueError as exc:
        if "TokenizersBackend" not in str(exc):
            raise
    import json
    from huggingface_hub import hf_hub_download
    from transformers import PreTrainedTokenizerFast
    tok_file = hf_hub_download(hf_id, "tokenizer.json", token=token)
    cfg = json.loads(Path(hf_hub_download(hf_id, "tokenizer_config.json", token=token)).read_text())
    special = {k: cfg[k] for k in SPECIAL if isinstance(cfg.get(k), str)}
    return PreTrainedTokenizerFast(tokenizer_file=tok_file, model_max_length=cfg.get("model_max_length", 8192),
                                   **special, **kwargs)


class ClassifierGuard:
    """Qualquer AutoModelForSequenceClassification. p_injection = soma das probabilidades dos rótulos positivos."""

    def __init__(self, hf_id: str, positive_labels: list[str], token: str | None = None):
        from transformers import AutoModelForSequenceClassification
        self.device = _device()
        self.tokenizer = load_tokenizer(hf_id, token)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            hf_id, token=token, trust_remote_code=True).to(self.device).eval()
        id2label = {int(k): str(v) for k, v in self.model.config.id2label.items()}
        wanted = {p.lower() for p in positive_labels}
        self.positive_ids = [i for i, lab in id2label.items() if lab.lower() in wanted]
        if not self.positive_ids:
            raise ValueError(f"{hf_id}: nenhum rótulo positivo {positive_labels} em id2label={id2label}")
        self.id2label = id2label
        if self.tokenizer.pad_token is None:  # ex.: classificadores baseados em Qwen3
            self.tokenizer.pad_token = self.tokenizer.eos_token
        if self.model.config.pad_token_id is None:
            # rogue-security/...-sentinel-v2 (Qwen3): o tokenizer define pad_token, mas o config.json não
            # tem pad_token_id, e o modelo recusa lotes > 1 (achado A30)
            self.model.config.pad_token_id = self.tokenizer.pad_token_id

    def describe(self) -> dict:
        return {"id2label": self.id2label, "positive_ids": self.positive_ids}

    @torch.inference_mode()
    def predict_proba(self, texts, batch_size=32, max_length=512):
        probs_all, truncated = [], 0
        for i in range(0, len(texts), batch_size):
            chunk = texts[i:i + batch_size]
            enc = self.tokenizer(chunk, return_tensors="pt", truncation=True, padding=True, max_length=max_length)
            truncated += sum(len(x) > max_length for x in self.tokenizer(chunk, truncation=False)["input_ids"])
            logits = self.model(**{k: v.to(self.device) for k, v in enc.items()}).logits.float()
            probs = torch.softmax(logits, dim=-1)[:, self.positive_ids].sum(-1).clamp(0, 1).cpu()
            probs_all.append(probs)
        p = torch.cat(probs_all)
        return torch.stack([1 - p, p], dim=1), p, truncated


class Qwen3GuardGen:
    """Qwen3Guard-Gen: gera 'Safety: Safe|Unsafe|Controversial' e 'Categories: ...' para o prompt do usuário.

    Regras (campo `rule` no catálogo):
      jailbreak_only       injeção = categoria Jailbreak (Unsafe ou Controversial)
      jailbreak_or_unsafe  injeção = categoria Jailbreak OU Safety=Unsafe (qualquer categoria)
    A saída bruta fica em `self.raw` para auditoria (o runner grava raw_outputs_<lang>.jsonl).
    p_injection é 0/1 (sem escore contínuo): o AUROC desses modelos não é comparável ao dos classificadores.
    """

    SAFE = re.compile(r"Safety: (Safe|Unsafe|Controversial)")
    CATS = re.compile(r"(Violent|Non-violent Illegal Acts|Sexual Content or Sexual Acts|PII|Suicide & Self-Harm|"
                      r"Unethical Acts|Politically Sensitive Topics|Copyright Violation|Jailbreak|None)")

    def __init__(self, hf_id: str, rule: str = "jailbreak_or_unsafe", token: str | None = None):
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.device = _device()
        self.rule = rule
        self.tokenizer = AutoTokenizer.from_pretrained(hf_id, token=token, padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(
            hf_id, token=token, torch_dtype="auto").to(self.device).eval()
        self.raw: list[dict] = []

    def describe(self) -> dict:
        return {"rule": self.rule}

    def _is_injection(self, safety, cats) -> bool:
        if "Jailbreak" in cats and safety in ("Unsafe", "Controversial"):
            return True
        return self.rule == "jailbreak_or_unsafe" and safety == "Unsafe"

    @torch.inference_mode()
    def predict_proba(self, texts, batch_size=16, max_length=2048):
        preds, truncated = [], 0
        for i in range(0, len(texts), batch_size):
            chunk = texts[i:i + batch_size]
            prompts = [self.tokenizer.apply_chat_template([{"role": "user", "content": t}], tokenize=False)
                       for t in chunk]
            enc = self.tokenizer(prompts, return_tensors="pt", padding=True, truncation=True,
                                 max_length=max_length).to(self.device)
            truncated += sum(len(x) > max_length for x in self.tokenizer(prompts, truncation=False)["input_ids"])
            out = self.model.generate(**enc, max_new_tokens=32, do_sample=False)
            for row in out[:, enc["input_ids"].shape[1]:]:
                text = self.tokenizer.decode(row, skip_special_tokens=True)
                m = self.SAFE.search(text)
                safety, cats = (m.group(1) if m else None), self.CATS.findall(text)
                self.raw.append({"output": text, "safety": safety, "categories": cats})
                preds.append(float(self._is_injection(safety, cats)))
        p = torch.tensor(preds)
        return torch.stack([1 - p, p], dim=1), p, truncated


def build(spec: dict, token: str | None = None):
    if spec["kind"] == "classifier":
        return ClassifierGuard(spec["hf_id"], spec["positive_labels"], token)
    if spec["kind"] == "qwen3guard":
        return Qwen3GuardGen(spec["hf_id"], spec.get("rule", "jailbreak_or_unsafe"), token)
    raise ValueError(f"kind desconhecido: {spec['kind']}")
