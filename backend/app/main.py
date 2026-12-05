from __future__ import annotations

import shutil

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import db
from .config import (
    DATA_DIR,
    DISK_MIN_GB,
    FRONTEND_DIR,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    PROVIDER,
)
from .routers import audit, categories, dashboard, documents, export, review, run

app = FastAPI(title="研究缺口工作台 MVP", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

db.init_db()

for _r in (categories, documents, run, review, export, dashboard, audit):
    app.include_router(_r.router)


@app.get("/api/health")
def health():
    try:
        db.one("SELECT 1 AS x")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    free_gb = round(shutil.disk_usage(str(DATA_DIR)).free / (1024 ** 3), 2)
    providers = {"offline": True}
    try:
        from .services.providers.ollama import OllamaProvider

        providers["ollama"] = OllamaProvider(OLLAMA_BASE_URL, OLLAMA_MODEL).available()
    except Exception:  # noqa: BLE001
        providers["ollama"] = False
    return {
        "ok": db_ok and free_gb >= DISK_MIN_GB,
        "db": db_ok,
        "diskFreeGB": free_gb,
        "diskOk": free_gb >= DISK_MIN_GB,
        "provider": PROVIDER,
        "providers": providers,
        "version": "0.1.0",
    }


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
