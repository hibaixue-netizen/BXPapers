from __future__ import annotations

import re

from pypdf import PdfReader

from .chunking import sentences

_CJK = re.compile(r"[\u4e00-\u9fff]")

_CARD_KW = {
    "method": ["method", "approach", "our method", "propose", "方法", "我们提出", "本文提出"],
    "conclusion": ["conclusion", "concluding", "summary", "结论", "总结", "综上"],
    "data": ["dataset", "datasets", "benchmark", "corpus", "数据集", "数据", "基准"],
}
_LIMIT_KW = [
    "limitation", "future work", "under-explored", "under explored", "remains",
    "lack", "lacks", "not yet", "insufficient", "bottleneck", "degrade",
    "degradation", "drops", "drop in", "open problem", "suffer",
    "局限", "不足", "未来工作", "尚未", "缺乏", "稀缺", "有待", "掉点",
    "瓶颈", "空白", "未研究", "进一步研究", "难以",
]


def _clean(t: str) -> str:
    t = (t or "").replace("\x00", " ")
    t = re.sub(r"[ \t]+", " ", t)
    # 合并 PDF 抽取产生的中文字间多余空格（如“发 现”->“发现”、“多 被”->“多被”）
    t = re.sub(r"(?<=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])[ \t]+"
               r"(?=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])", "", t)
    return t


def _split_paragraphs(text: str) -> list[str]:
    text = _clean(text).strip()
    if not text:
        return []
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) <= 1:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) > 1:
            blocks, buf = [], []
            for ln in lines:
                buf.append(ln)
                joined = " ".join(buf)
                if len(joined) >= 260 or (ln.endswith((".", "。", "!", "?", "！", "？")) and len(joined) >= 120):
                    blocks.append(joined)
                    buf = []
            if buf:
                blocks.append(" ".join(buf))
        else:
            blocks = lines
    out = []
    for b in blocks:
        if len(b) <= 520:
            out.append(b)
            continue
        cur = ""
        for s in re.split(r"(?<=[。.!?！？])\s+", b):
            cur = (cur + " " + s).strip() if cur else s
            if len(cur) >= 380:
                out.append(cur)
                cur = ""
        if cur:
            out.append(cur)
    return out


def detect_lang(text: str) -> str:
    cjk = len(_CJK.findall(text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk == 0 and latin == 0:
        return "未知"
    if cjk > 0 and cjk >= latin * 0.2:
        return "中文"
    return "English"


def _extract_card(pages: list[dict]) -> dict:
    flat = [(p["page"], i, t) for p in pages for i, t in enumerate(p["paragraphs"])]

    def after_section(kws: list[str]) -> str:
        for idx, (_pg, _i, t) in enumerate(flat):
            head = t[:80].lower()
            if any(k in head for k in kws):
                if idx + 1 < len(flat):
                    return flat[idx + 1][2]
                return t
        return ""

    research_q = ""
    if flat:
        first = flat[0][2]
        research_q = " ".join(sentences(first)[:2])[:220] or first[:220]

    method = after_section(_CARD_KW["method"])
    if not method:
        method = " ".join(sentences(flat[0][2])[:2])[:200] if flat else ""

    conclusion = after_section(_CARD_KW["conclusion"])

    data_hits: list[str] = []
    lim_hits: list[str] = []
    for _pg, _i, t in flat:
        for s in sentences(t):
            low = s.lower()
            if any(k in low for k in _CARD_KW["data"]) and len(data_hits) < 2:
                data_hits.append(s)
            if any(k in low for k in _LIMIT_KW) and len(lim_hits) < 3:
                lim_hits.append(s)

    return {
        "research_question": (research_q or "未提取")[:400],
        "method": (method or "未提取")[:400],
        "data": ("；".join(data_hits) or "未提取")[:400],
        "conclusion": (conclusion or "未提取")[:400],
        "limitations": ("；".join(lim_hits) or "未提取")[:400],
    }


def parse_document(path: str) -> dict:
    """Parse a PDF into page/paragraph structure with a heuristic document card."""
    reader = PdfReader(path)
    pages: list[dict] = []
    full_text_parts: list[str] = []
    for pi, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        full_text_parts.append(txt)
        pages.append({"page": pi + 1, "paragraphs": _split_paragraphs(txt)})
    full_text = "\n".join(full_text_parts)
    has_text = len(full_text.strip()) >= 40
    card = _extract_card(pages) if has_text else {
        "research_question": "未提取", "method": "未提取", "data": "未提取",
        "conclusion": "未提取", "limitations": "未提取",
    }
    return {
        "pages": pages,
        "has_text_layer": has_text,
        "anchorable": has_text,
        "lang": detect_lang(full_text),
        "card": card,
    }
