from __future__ import annotations

import re
import uuid

from .chunking import clean_theme, jaccard, sentences, tokens

# 中文「发现性」句式（陈述结论，非缺口）；若无缺口线索则不应被识别为缺口
_ZH_FINDING = re.compile(
    r"(研究发现|研究结果表明|研究表明|研究结果显示|结果显示|结果表明|结果发现|"
    r"实证研究发现|实证结果表明|分析表明|分析结果显示|进一步研究发现|"
    r"这(表明|说明|意味着)|这进一步说明)"
)
# 中文「缺口线索」：出现则即便含发现性措辞也视为缺口
_ZH_GAPCUE = re.compile(
    r"(有待|尚待|尚需|仍需|需要|需|建议|值得|可|宜|应)\s*(进一步)?\s*"
    r"(研究|探索|扩展|拓展|深入|验证|检验|挖掘|探讨|完善|补充)"
    r"|(研究空白|空白|缺乏|缺少|缺失|不足|尚未|未被|未研究|未充分|有待|稀缺|有待于)"
)


def _zh_is_finding(s: str) -> bool:
    """中文句：含发现性措辞且无缺口线索 → 结论陈述，不应算作缺口。"""
    return bool(_ZH_FINDING.search(s)) and not _ZH_GAPCUE.search(s)

# 维度关键词（中英混合）
TRANSFER = [
    "not yet applied", "not been applied", "has not been applied", "尚未应用", "尚未迁移",
    "尚未被应用", "未被应用到", "迁移到", "applied to", "edge deployment", "edge device",
    "cross-domain", "跨领域", "跨模态应用", "边缘部署", "工业场景", "临床", "真实场景",
]
UNEXPLORED = [
    "under-explored", "under explored", "unexplored", "open problem", "not yet studied",
    "lacks a unified", "lack a unified", "lacks a benchmark", "lack a benchmark",
    "future work", "future direction", "尚未研究", "未研究", "研究空白", "空白",
    "缺少统一", "缺乏统一", "有待探索", "未被研究", "未来工作", "进一步研究", "有待",
]
LIMITATION = [
    "limitation", "degrades", "degradation", "drop in", "drops", "insufficient",
    "bottleneck", "suffer", "accuracy loss", "受限", "局限", "不足", "掉点",
    "瓶颈", "难以", "精度损失", "精度下降", "受限于",
]

_DIM_ORDER = {"应用迁移": 0, "未研究空白": 1, "方法局限": 2}

# 单任务缺口上限：按下方排序（维度→非推断优先→覆盖数）取前 N 条
MAX_GAPS = 10


def classify(sentence: str) -> str | None:
    low = sentence.lower()
    if _zh_is_finding(sentence):
        return None
    if any(k in low for k in TRANSFER):
        return "应用迁移"
    if any(k in low for k in UNEXPLORED):
        return "未研究空白"
    if any(k in low for k in LIMITATION):
        return "方法局限"
    return None


def _candidates(doc_items: list[dict]) -> list[dict]:
    """doc_items: [{doc_id,title,doc_title,page,para,text}] -> sentence-level candidates."""
    out = []
    for it in doc_items:
        for s in sentences(it["text"]):
            if len(s) < 14 or len(s) > 320:
                continue
            dim = classify(s)
            if not dim:
                continue
            out.append({
                "dimension": dim,
                "quote": s,
                "context": it["text"],
                "doc_id": it["doc_id"],
                "doc_title": it.get("doc_title") or it.get("title") or "",
                "page": it["page"],
                "para": it["para"],
            })
    return out


def _synthesize_gap(dimension: str, core: str, coverage: int, is_inference: bool) -> str:
    """把同簇多篇证据 + 维度语义 + 覆盖篇数归纳成一句「缺口陈述」（非原文摘录）。"""
    who = "单篇文献提示" if is_inference else f"{coverage} 篇文献共同指出"
    if dimension == "方法局限":
        body = (f"现有方法在「{core}」上仍存在局限，性能/稳健性不足，"
                f"缺少对其成因的系统性分析与通用解法")
    elif dimension == "未研究空白":
        body = f"「{core}」方向尚未被充分研究，缺乏系统性探索与统一评测"
    else:  # 应用迁移
        body = (f"「{core}」尚未在目标场景得到系统验证，"
                f"迁移可行性与性能边界不明")
    return f"{body}（{who}）。"


def _cluster(cands: list[dict], threshold: float = 0.30) -> list[list[dict]]:
    clusters: list[list[dict]] = []
    cluster_tokens: list[set[str]] = []
    for c in cands:
        tk = tokens(c["quote"])
        best, best_sim = -1, 0.0
        for i, ct in enumerate(cluster_tokens):
            if clusters[i][0]["dimension"] != c["dimension"]:
                continue
            sim = jaccard(tk, ct)
            if sim > best_sim:
                best, best_sim = i, sim
        if best >= 0 and best_sim >= threshold:
            clusters[best].append(c)
            cluster_tokens[best] |= tk
        else:
            clusters.append([c])
            cluster_tokens.append(set(tk))
    return clusters


def generate(doc_items: list[dict]) -> list[dict]:
    """Deterministic grounded gap generation across three dimensions."""
    cands = _candidates(doc_items)
    clusters = _cluster(cands)
    gaps = []
    for cluster in clusters:
        dim = cluster[0]["dimension"]
        distinct_docs = {c["doc_id"] for c in cluster}
        coverage = len(distinct_docs)
        # 每条证据去重（同 doc 取一条），最多 3 条
        evidence = []
        seen_docs = set()
        for c in cluster:
            if c["doc_id"] in seen_docs:
                continue
            seen_docs.add(c["doc_id"])
            evidence.append({
                "doc_id": c["doc_id"], "doc_title": c["doc_title"],
                "page": c["page"], "para": c["para"],
                "quote": c["quote"], "context": c["context"],
            })
            if len(evidence) >= 3:
                break
        # 代表主题 = 覆盖 cluster 词最多的句子抽出的核心短语
        cluster_tokens = set().union(*(tokens(c["quote"]) for c in cluster))
        medoid = max(cluster, key=lambda c: len(tokens(c["quote"]) & cluster_tokens))
        core = clean_theme(medoid["quote"])[:80]

        if coverage >= 2:
            consistency = "高"
        elif len(cluster) >= 2:
            consistency = "中"
        else:
            consistency = "低"
        if coverage >= 3:
            confidence = "高"
        elif coverage == 2 or (coverage == 1 and len(cluster) >= 2):
            confidence = "中"
        else:
            confidence = "低"
        is_inference = coverage < 2
        note = "仅单一文献支撑，标为推断（证据不足，不计入有效缺口）" if is_inference else "多篇文献交叉印证"
        description = _synthesize_gap(dim, core, coverage, is_inference)

        gaps.append({
            "_gid": "g" + uuid.uuid4().hex[:12],
            "description": description,
            "theme": core[:60],
            "dimension": dim,
            "coverage": coverage,
            "consistency": consistency,
            "confidence": confidence,
            "is_inference": is_inference,
            "note": note,
            "evidence": evidence,
            "_cluster_size": len(cluster),
        })

    # 排序：维度顺序 -> 非推断优先 -> 覆盖数
    gaps.sort(key=lambda g: (_DIM_ORDER.get(g["dimension"], 9), g["is_inference"], -g["coverage"]))
    return gaps[:MAX_GAPS]
