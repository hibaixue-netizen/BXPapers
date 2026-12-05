from __future__ import annotations

import re

_SENT_RE = re.compile(r"[^。.!?！？\n]+[。.!?！？]?")


def sentences(text: str) -> list[str]:
    """Split text into sentences; each returned item is a contiguous substring of text."""
    out = []
    for m in _SENT_RE.finditer(text):
        s = m.group(0).strip()
        if s:
            out.append(s)
    return out


def tokens(text: str) -> set[str]:
    """Coarse token set for similarity: lowercased latin words + CJK bi-grams."""
    text = text.lower()
    latin = re.findall(r"[a-z][a-z\-]+", text)
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    grams = {cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)}
    return set(latin) | grams


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def clean_theme(desc: str) -> str:
    """把一条论文原句压成较干净的主题短语（去套话/句尾），供缺口合成与拟题使用。"""
    s = (desc or "").strip().rstrip("。.；;！!")
    # 应用迁移类：抽取"applied/transferred to X"中的目标场景 X
    m = re.search(
        r"(?:applied|transferred|extended|deployed|tested|evaluated|used)\s+to\s+(.+?)(?:\s+yet)?$",
        s, re.I,
    )
    if m:
        return m.group(1).strip(" .")
    # 方法局限类：去"A key limitation is that"等套话
    s = re.sub(
        r"^(a|an|the)\s+(key|major|main|primary|notable|significant|critical)\s+"
        r"limitation(s)?(\s+of\s+(this|the)\s+(work|paper|method|approach))?\s+(is|remains)\s+(that\s+)?",
        "", s, flags=re.I,
    )
    s = re.sub(r"^(a|an|the)\s+limitation(s)?(\s+of\s+.*?)?\s+(is|remains)\s+(that\s+)?", "", s, flags=re.I)
    s = re.sub(r"^(this|the)\s+(work|paper|method|approach|study)\s+(is|remains|has|have)\s+", "", s, flags=re.I)
    # 未研究空白类：去句尾"is under-explored"等
    s = re.sub(r"\s+(is|are|remains?)\s+(still\s+)?(largely\s+)?(under-explored|under explored|unexplored)$", "", s, flags=re.I)
    s = re.sub(r"\s+(is|are|remains?)\s+(still\s+)?(largely\s+)?(an?\s+open\s+problem|unclear|unknown)$", "", s, flags=re.I)
    # "is/are (not yet/not fully) evaluated/reported/..."/"has not yet been explored" 等句尾断言
    s = re.sub(
        r"\s+(is|are|remains?|has|have)\s+(not\s+)?(yet\s+)?(fully\s+|systematically\s+|widely\s+)?"
        r"(been\s+)?(explored|studied|investigated|evaluated|reported|established|validated|quantified|available)$",
        "", s, flags=re.I,
    )
    # "lacks (systematic) evaluation"/"has (little/no) ..." 等谓语残句
    s = re.sub(
        r"\s+(lacks?|has|have)\s+(no|little|few|insufficient|limited)\s+.{0,40}$", "", s, flags=re.I,
    )
    s = re.sub(r"\s+lacks?\s+(systematic\s+|thorough\s+|proper\s+|adequate\s+)?(evaluation|study|analysis|validation|investigation)$", "", s, flags=re.I)
    # —— 中文句：先合并字间空格；去前置发现性/百分比引导语；去句尾"有待进一步…"/"不足"等 ——
    if re.search(r"[\u4e00-\u9fff]", s):
        s = re.sub(r"(?<=[\u4e00-\u9fff])[ \t]+(?=[\u4e00-\u9fff])", "", s)
        s = re.sub(
            r"^(进一步研究)?(研究发现|研究结果表明|研究表明|研究结果显示|结果显示|结果表明|"
            r"结果发现|实证研究发现|分析表明|分析结果显示|进一步研究发现|"
            r"这(表明|说明|意味着)|因此[，,]?|综上[，,]?|具体而言[，,]?|同时[，,]?|此外[，,]?)\s*[，,：:]?\s*",
            "", s,
        )
        s = re.sub(r"^\d+(\.\d+)?%\s*[，,]\s*(这)?(表明|说明|意味着)\s*[，,：:]?\s*", "", s)
        s = re.sub(r"[，,；;]?\s*(仍|亦|均|也)?\s*(有待|尚待|尚需|仍需|需要)\s*(进一步)?\s*"
                   r"(研究|探索|扩展|拓展|深入|验证|检验|挖掘|探讨|完善|补充)[^，,。；;]{0,12}\s*[。.]?$", "", s)
        s = re.sub(r"[，,；;]?\s*(仍|亦|均|也)?\s*(有待|尚待|尚需|仍需)\s*(进一步)?\s*"
                   r"(加强|完善|深入|扩展|拓展|探讨|验证|检验|推进)\s*[。.]?$", "", s)
        s = re.sub(r"\s*方向?上?尚未被?充分?研究$", "", s)
        s = re.sub(r"[，,；;]?\s*(因|但|而|故|所以|从而|进而|与此同时|另一方面)\s*.{0,10}$", "", s)
        s = re.sub(r"(仍|依然|还|尚)?(存在|面临|有)(明显|显著|诸多|一些|较多)?的?"
                   r"(不足|局限|问题|缺陷|瓶颈|挑战)$", "", s)
        return (s.strip(" ，,、。；;") or (desc or "")[:32])[:32]
    return s.strip(" ，,、") or (desc or "")[:60]
