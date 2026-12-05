from __future__ import annotations

from ..gapanalysis import generate as gen_gaps
from ..topics import derive as derive_topics


class OfflineProvider:
    """Deterministic grounded generation (default, runs offline, zero model deps)."""

    name = "offline"

    def generate(self, doc_items: list[dict], cards: dict):
        gaps = gen_gaps(doc_items)
        topics = derive_topics(gaps, cards)
        meta = {"provider": "offline", "model": "deterministic-offline"}
        return gaps, topics, meta
