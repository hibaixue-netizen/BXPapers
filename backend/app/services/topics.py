from __future__ import annotations

import re

from .chunking import clean_theme

_CONF_RANK = {"高": 3, "中": 2, "低": 1}
_CJK = re.compile(r"[\u4e00-\u9fff]")


def _has_cjk(s: str) -> bool:
    return bool(_CJK.search(s or ""))


def _feasibility(cards: dict, dimension: str) -> dict:
    data_basis = "公开/自备数据集"
    for c in cards.values():
        d = (c.get("data") or "").strip()
        if d and d != "未提取":
            data_basis = d[:80]
            break
    method = "文献归纳 + 原型验证"
    if dimension == "方法局限":
        method = "对照实验 + 改进原型"
    elif dimension == "应用迁移":
        method = "目标场景适配 + 验证实验"
    return {"data": data_basis, "compute": "16GB/7B 可起步", "method": method, "cycle": "6–12 个月"}


def _titles(dimension: str, core: str, angle: str | None = None):
    """由缺口主题 + 维度生成中英对照论文题目、研究问题与创新点（确定性模板，接 LLM 时再精修）。"""
    # 中文主题不再原样嵌入英文题目（避免中英混杂）；英文用中性骨架，待 LLM 精修
    cjk = _has_cjk(core)
    if angle == "benchmark" or (dimension == "未研究空白" and angle is None):
        zh = f"「{core}」的系统性研究与统一评测"
        en = ("A Systematic Study of the Target Research Area: Foundations and Benchmarks"
              if cjk else f"A Systematic Study of {core}: Foundations and Benchmarks")
        rq = f"「{core}」的现状、关键问题与评测基准如何系统界定？"
        contrib = "覆盖该主题的系统性梳理与统一评测基准"
    elif angle == "transfer" or dimension == "应用迁移":
        zh = f"「{core}」的迁移验证与边界研究"
        en = ("Transferring the Target Method to Real-World Scenarios: "
              "Feasibility, Boundaries and Validation"
              if cjk else f"Transferring {core}: Feasibility, Boundaries and Validation")
        rq = f"「{core}」在目标场景的可行性与性能边界如何？"
        contrib = "目标场景下的可行性/边界系统验证"
    else:
        zh = f"面向「{core}」的改进方法与实证研究"
        en = ("Improving the Target Method: Design and Empirical Study"
              if cjk else f"An Improved Method for {core}: Design and Empirical Study")
        rq = f"如何在保证通用性的前提下缓解「{core}」并给出可复现方案？"
        contrib = "针对性改进与可复现的对照实验"
    return zh, en, rq, contrib


def _topic_from_gap(gap: dict, cards: dict, angle: str | None = None) -> dict:
    dim = gap["dimension"]
    core = (gap.get("theme") or clean_theme(gap["description"]))[:60]
    zh, en, rq, contrib = _titles(dim, core, angle)
    feas = _feasibility(cards, dim)
    ev = gap["evidence"][0] if gap.get("evidence") else None
    return {
        "statement": zh[:200],
        "title_zh": zh[:200],
        "title_en": en[:200],
        "research_question": rq[:200],
        "source_gap_ids": [gap["_gid"]],
        "innovation": f"创新点：{contrib}",
        "feasibility": feas,
        "data_basis": feas["data"],
        "evidence": [ev] if ev else [],
    }


def derive(gaps: list[dict], cards: dict) -> list[dict]:
    """Derive candidate topics from ALL valid gaps (not just the first three).

    One topic per valid gap; if fewer than 3, top up with cross-gap combined / multi-angle
    topics so the node still yields >=3 candidates. Every topic cites >=1 gap + grounded evidence.
    """
    if not gaps:
        return []
    ordered = sorted(
        gaps,
        key=lambda g: (g["is_inference"], -_CONF_RANK.get(g["confidence"], 0), -g["coverage"]),
    )
    valid = [g for g in ordered if not g["is_inference"]]
    pool = valid or ordered

    # 每个有效缺口都产出一个候选选题
    topics: list[dict] = [_topic_from_gap(g, cards) for g in pool]

    # 不足 3 个时补齐（联合 / 多角度），保证节点至少 3 个候选
    if len(topics) < 3:
        if len(pool) >= 2:
            combined = dict(pool[0])
            combined["evidence"] = pool[0]["evidence"] + pool[1]["evidence"]
            combined["theme"] = f"{pool[0].get('theme', '')} + {pool[1].get('theme', '')}"
            t = _topic_from_gap(combined, cards)
            t0 = (pool[0].get("theme") or clean_theme(pool[0]["description"]))[:24]
            t1 = (pool[1].get("theme") or clean_theme(pool[1]["description"]))[:24]
            t["title_zh"] = f"联合「{t0}」与「{t1}」的综合方法研究"[:200]
            t["statement"] = t["title_zh"]
            t["source_gap_ids"] = [pool[0]["_gid"], pool[1]["_gid"]]
            topics.append(t)
        else:
            g = pool[0]
            topics.append(_topic_from_gap(g, cards, angle="benchmark"))
            topics.append(_topic_from_gap(g, cards, angle="method"))
            topics.append(_topic_from_gap(g, cards, angle="transfer"))

    # 去重（同中文题目）+ 剔除无证据者
    seen: set[str] = set()
    uniq: list[dict] = []
    for t in topics:
        if not t.get("evidence") or t["title_zh"] in seen:
            continue
        seen.add(t["title_zh"])
        uniq.append(t)
    return uniq[:8]
