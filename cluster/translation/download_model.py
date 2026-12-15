#!/usr/bin/env python3
"""Baixa um snapshot Hugging Face para uma pasta local sincronizável."""

import argparse
import os
from pathlib import Path

from huggingface_hub import snapshot_download


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-id", default="Qwen/Qwen3.8-27B")
    parser.add_argument("--output-dir", type=Path, default=Path("models/Qwen3.8-27B"))
    parser.add_argument("--revision", default=None)
    parser.add_argument("--max-workers", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    load_env(Path(__file__).resolve().parents[1] / ".env")
    # O .env também é usado pelo job offline; o downloader precisa consultar o Hub.
    os.environ["HF_HUB_OFFLINE"] = "0"
    os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = str(args.timeout)
    os.environ["HF_HUB_ETAG_TIMEOUT"] = str(args.timeout)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    print(f"Baixando {args.repo_id} para {args.output_dir.resolve()} (workers={args.max_workers})", flush=True)
    snapshot_download(
        repo_id=args.repo_id,
        local_dir=str(args.output_dir),
        revision=args.revision,
        token=token,
        max_workers=args.max_workers,
    )
    print("Download concluído.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
