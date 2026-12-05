from __future__ import annotations

import httpx

from ..gapanalysis import generate as gen_gaps
from ..topics import derive as derive_topics


class OllamaProvider:
    """Optional local-LLM adapter (Qwen2.5-7B via Ollama).

    Grounding is preserved: evidence quotes always come from the deterministic
    extractor; the model only refines gap *wording*. Any failure falls back to
    offline output, so the route never breaks when the model is absent.
    """

    name = "ollama"

    def __init__(self, base: str, model: str):
        self.base = base.rstrip("/")
        self.model = model

    def available(self) -> bool:
        try:
            r = httpx.get(self.base + "/api/tags", timeout=1.5)
            return r.status_code == 200
        except Exception:
            return False

    def _one(self, prompt: str) -> str:
        try:
            r = httpx.post(
                self.base + "/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.3, "num_ctx": 4096},
                },
                timeout=180,
            )
            if r.status_code == 200:
                return (r.json().get("response") or "").strip()
        except Exception:
            pass
        return ""

    def generate(self, doc_items: list[dict], cards: dict):
        # 证据锚点仍由确定性引擎产出（保证 grounded）；LLM 只负责“归纳缺口陈述 + 拟题”
        gaps = gen_gaps(doc_items)
        for g in gaps:
            quotes = " ".join(
                (e.get("quote") or "")[:160] for e in g.get("evidence", [])[:3]
            ).strip()
            if not quotes:
                continue
            txt = self._one(
                "下面是若干文献原文片段。请据此归纳出一个**学术研究缺口**"
                "（gaps in the literature：现有研究尚不清楚/尚缺乏/需进一步探究之处）。\n"
                "要求：只输出一句话，不超过 60 字；必须用自己的话归纳，不得照抄原文；"
                "不要引号、书名号、前缀。\n"
                f"【维度】{g['dimension']}\n【片段】{quotes}\n只输出这一句："
            )
            txt = txt.strip().strip("《》\"“”'`")
            if 8 <= len(txt) <= 160:
                g["description"] = txt
                g["theme"] = txt[:60]
        topics = derive_topics(gaps, cards)
        gid2desc = {g["_gid"]: g["description"] for g in gaps}
        for t in topics:
            stmt = "；".join(
                gid2desc.get(gid, "") for gid in t.get("source_gap_ids", [])
            ).strip() or (t.get("statement") or "")
            self._refine_titles(t, stmt)
        return gaps, topics, {"provider": "ollama", "model": self.model}

    def _refine_titles(self, t: dict, statement: str) -> None:
        """基于缺口陈述用模型拟中英对照题目 + 研究问题（严格三行标签输出；失败保留确定性模板）。"""
        txt = self._one(
            "基于下面的研究缺口，给出中英对照论文题目与研究问题。"
            "严格按三行输出，每行以标签开头：\n"
            "中: <一句中文论文题目，不加书名号>\n"
            "EN: <对应英文论文题目>\n"
            "问: <一句研究问题>\n\n"
            "研究缺口：" + (statement or "")
        )
        zh = en = rq = ""
        for line in txt.splitlines():
            s = line.strip()
            if s.startswith("中:"):
                zh = s[2:].strip(" 《》")
            elif s[:3].upper() == "EN:":
                en = s[3:].strip()
            elif s.startswith("问:") or s.startswith("问："):
                rq = s[2:].strip()
        if 4 <= len(zh) <= 200:
            t["title_zh"] = zh
            t["statement"] = zh
        if 4 <= len(en) <= 200:
            t["title_en"] = en
        if 4 <= len(rq) <= 200:
            t["research_question"] = rq
