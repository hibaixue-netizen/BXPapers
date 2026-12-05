from __future__ import annotations

import re


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).lower()


def quote_on_page(quote: str, page_text: str) -> bool:
    """Grounded check: quote (whitespace-insensitive) must be a substring of the page text."""
    q = _norm(quote)
    if not q:
        return False
    return q in _norm(page_text)


def locate(quote: str, pages: list[dict]) -> tuple[int, int] | None:
    """Return (page, para) where quote is found; pages=[{page, paragraphs:[str]}]."""
    for p in pages:
        for i, para in enumerate(p.get("paragraphs", [])):
            if quote_on_page(quote, para):
                return p["page"], i
    return None
