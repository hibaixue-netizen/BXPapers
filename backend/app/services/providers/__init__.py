from __future__ import annotations

from ...config import OLLAMA_BASE_URL, OLLAMA_MODEL, PROVIDER
from .offline import OfflineProvider


def get_provider(name: str | None = None):
    """Select generation provider. offline is default & always available; ollama optional."""
    n = (name or PROVIDER or "offline").lower()
    if n == "ollama":
        try:
            from .ollama import OllamaProvider

            p = OllamaProvider(OLLAMA_BASE_URL, OLLAMA_MODEL)
            if p.available():
                return p
        except Exception:
            pass
    return OfflineProvider()
