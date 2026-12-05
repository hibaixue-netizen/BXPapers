from __future__ import annotations

import io

from .. import db
from . import results


def build_markdown(task_id: str) -> str:
    r = results.get_results(task_id)
    if not r:
        return "# 无任务\n"
    t = r["task"]
    lines: list[str] = []
    lines.append(f"# {t['name']} · 第{t['runIndex']}次 · 研究缺口与选题报告\n")
    lines.append(f"> 生成引擎：{t.get('provider') or 'offline'} ｜ 完成：{t.get('finishedAt') or ''}\n")
    lines.append("## 一、概览")
    lines.append(f"文献 {t['docCount']} 篇；缺口 {t['gapCount']} 条；候选选题 {t['topicCount']} 个。\n")
    lines.append("## 二、研究缺口清单")
    for i, g in enumerate(r["gaps"], 1):
        flag = " · 推断(不计入有效)" if g["inference"] else ""
        lines.append(
            f"{i}. [{g['dimension']}] {g['description']}"
            f"（覆盖 {g['coverage']} 篇 · 一致性 {g['consistency']} · 置信度 {g['confidence']}{flag}）"
        )
        for e in g["evidence"]:
            lines.append(f"   - 证据：{e.get('docTitle', '')} p.{e['page']} 第{e['para'] + 1}段：「{e['quote']}」")
    lines.append("\n## 三、候选选题与论证")
    for i, tp in enumerate(r["topics"], 1):
        f = tp.get("feasibility") or {}
        lines.append(f"{i}. 《{tp.get('titleZh') or tp['statement']}》")
        if tp.get("titleEn"):
            lines.append(f"   - Title (EN): {tp['titleEn']}")
        if tp.get("researchQuestion"):
            lines.append(f"   - 研究问题：{tp['researchQuestion']}")
        lines.append(f"   - 来源缺口：{', '.join(tp['sourceGapIds'])}")
        lines.append(f"   - 创新点：{tp['innovation']}")
        lines.append(
            f"   - 可行性：数据={f.get('data', '')}；算力={f.get('compute', '')}；"
            f"方法={f.get('method', '')}；周期={f.get('cycle', '')}"
        )
    referenced: list[str] = []
    seen_ids: set[str] = set()
    for obj in r["gaps"] + r["topics"]:
        for e in obj["evidence"]:
            did = e.get("docId")
            if did and did not in seen_ids:
                seen_ids.add(did)
                referenced.append(did)

    lines.append("\n## 四、引用文献对照表")
    if referenced:
        q = ",".join("?" * len(referenced))
        drows = db.rows(
            f"SELECT d.id,d.title,d.authors,d.year,d.venue,c.research_question,c.method,"
            f"c.data,c.conclusion,c.limitations FROM documents d "
            f"LEFT JOIN cards c ON c.doc_id=d.id WHERE d.id IN ({q})",
            tuple(referenced),
        )
        byid = {d["id"]: d for d in drows}

        def cell(v) -> str:
            s = str(v) if v not in (None, "") else "—"
            return s.replace("|", "/").replace("\n", " ")[:120]

        lines.append("| 文献ID | 标题 | 作者 | 年份 | 来源 | 研究问题 | 方法 | 数据 | 结论 | 局限 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for did in referenced:
            d = byid.get(did)
            if not d:
                continue
            lines.append("| " + " | ".join([
                cell(d["id"]), cell(d["title"]), cell(d["authors"]), cell(d["year"]),
                cell(d["venue"]), cell(d["research_question"]), cell(d["method"]),
                cell(d["data"]), cell(d["conclusion"]), cell(d["limitations"]),
            ]) + " |")
    else:
        lines.append("（无引用文献）")

    lines.append("\n## 五、证据锚点（页码/段落/原文摘录）")
    lines.append("| 文献 | 页码 | 段落 | 原文摘录 |")
    lines.append("|---|---|---|---|")
    seen = set()
    for g in r["gaps"]:
        for e in g["evidence"]:
            key = (e.get("docId"), e["page"], e["para"], e["quote"])
            if key in seen:
                continue
            seen.add(key)
            lines.append(
                f"| {e.get('docTitle', '')} | p.{e['page']} | 第{e['para'] + 1}段 | {e['quote'][:100]} |"
            )
    return "\n".join(lines) + "\n"


def build_docx(task_id: str) -> bytes:
    from docx import Document

    md = build_markdown(task_id)
    doc = Document()
    for line in md.splitlines():
        if line.startswith("# "):
            doc.add_heading(line[2:], level=0)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=1)
        elif line.strip():
            doc.add_paragraph(line.strip())
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
