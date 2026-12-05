from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # mvp/
DATA_DIR = BASE_DIR / "data"
FILES_DIR = DATA_DIR / "files"
SAMPLES_DIR = BASE_DIR / "samples"
DB_PATH = Path(os.environ["RGW_DB_PATH"]) if os.environ.get("RGW_DB_PATH") else DATA_DIR / "app.db"
FRONTEND_DIR = BASE_DIR / "frontend"

for _d in (DATA_DIR, FILES_DIR, SAMPLES_DIR, DB_PATH.parent):
    _d.mkdir(parents=True, exist_ok=True)

# 生成引擎：offline（默认，确定性 grounded）| ollama（本地大模型适配缝）
PROVIDER = os.environ.get("RGW_PROVIDER", "offline").strip().lower()
OLLAMA_BASE_URL = os.environ.get("RGW_OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("RGW_OLLAMA_MODEL", "qwen2.5:7b")

MAX_DOCS_PER_NODE = 50
REVIEW_COMMENT_MAX = 20
DISK_MIN_GB = 2.0
