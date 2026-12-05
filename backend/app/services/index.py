from __future__ import annotations

import math
from collections import Counter

from .chunking import tokens


class BM25:
    """Lightweight in-memory BM25 over paragraph chunks.

    Adapter seam: replace with bge-m3 + FAISS later without changing callers.
    docs: list of {"doc_id","page","para","text"}
    """

    def __init__(self, docs: list[dict]):
        self.docs = docs
        self.tfs = [Counter(tokens(d["text"])) for d in docs]
        self.lens = [sum(c.values()) for c in self.tfs]
        self.avg = (sum(self.lens) / len(self.lens)) if self.lens else 0.0
        df = Counter()
        for tf in self.tfs:
            for w in tf:
                df[w] += 1
        n = len(docs)
        self.idf = {w: math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5)) for w in df}
        self.k1, self.b = 1.5, 0.75

    def search(self, query: str, k: int = 6) -> list[dict]:
        q = tokens(query)
        scored = []
        for i, tf in enumerate(self.tfs):
            s = 0.0
            for w in q:
                if w not in tf:
                    continue
                f = tf[w]
                dl = self.lens[i] or 1
                s += self.idf.get(w, 0.0) * (f * (self.k1 + 1)) / (
                    f + self.k1 * (1 - self.b + self.b * dl / (self.avg or 1))
                )
            if s > 0:
                scored.append((s, self.docs[i]))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"score": round(s, 4), **d} for s, d in scored[:k]]
