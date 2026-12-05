from __future__ import annotations

import json
import threading
import time
import uuid

from .. import db
from .grounding import quote_on_page
from .providers import get_provider


def _descendants(category_id: str) -> list[str]:
    cats = db.rows("SELECT id,parent_id FROM categories")
    children: dict[str | None, list[str]] = {}
    for c in cats:
        children.setdefault(c["parent_id"], []).append(c["id"])
    out: list[str] = []
    stack = [category_id]
    while stack:
        x = stack.pop()
        if x in out:
            continue
        out.append(x)
        stack.extend(children.get(x, []))
    return out


def _set(task_id: str, **kw) -> None:
    if not kw:
        return
    sets = ", ".join(f"{k}=?" for k in kw)
    with db.conn() as c:
        c.execute(f"UPDATE tasks SET {sets} WHERE id=?", (*kw.values(), task_id))


def _load_items(doc_ids: list[str]) -> list[dict]:
    if not doc_ids:
        return []
    q = ",".join("?" * len(doc_ids))
    rows = db.rows(
        f"SELECT p.doc_id, p.page, p.para, p.text, d.title FROM docpages p "
        f"JOIN documents d ON d.id=p.doc_id WHERE p.doc_id IN ({q}) "
        f"ORDER BY p.doc_id, p.page, p.para",
        tuple(doc_ids),
    )
    return [{
        "doc_id": r["doc_id"], "doc_title": r["title"],
        "page": r["page"], "para": r["para"], "text": r["text"],
    } for r in rows]


def _load_cards(doc_ids: list[str]) -> dict:
    if not doc_ids:
        return {}
    q = ",".join("?" * len(doc_ids))
    rows = db.rows(f"SELECT * FROM cards WHERE doc_id IN ({q})", tuple(doc_ids))
    return {r["doc_id"]: {
        "research_question": r["research_question"], "method": r["method"],
        "data": r["data"], "conclusion": r["conclusion"], "limitations": r["limitations"],
    } for r in rows}


def start_run(category_id: str, provider_name: str | None = None) -> str:
    cat = db.one("SELECT * FROM categories WHERE id=?", (category_id,))
    if not cat:
        raise ValueError("分类节点不存在")
    with db.conn() as c:
        m = c.execute(
            "SELECT MAX(run_index) AS m FROM tasks WHERE category_id=?", (category_id,)
        ).fetchone()["m"] or 0
        tid = db.new_id("t")
        run = m + 1
        c.execute(
            "INSERT INTO tasks(id,name,category_id,run_index,status,stage,progress,"
            "started_at,provider,params,seed) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (tid, cat["name"], category_id, run, "进行中", "准备", 0, db.now(),
             provider_name or "", "temperature=0.2, top_p=0.9", 42),
        )
    threading.Thread(target=_run, args=(tid,), daemon=True).start()
    return tid


def _persist(task_id: str, t, gaps: list[dict], topics: list[dict]) -> tuple[int, int]:
    with db.conn() as c:
        kept: set[str] = set()
        ordg = 0
        for g in gaps:
            ev = []
            for e in g["evidence"]:
                row = c.execute(
                    "SELECT text FROM docpages WHERE doc_id=? AND page=? AND para=?",
                    (e["doc_id"], e["page"], e["para"]),
                ).fetchone()
                if row and quote_on_page(e["quote"], row["text"]):
                    ev.append(e)
            if not ev:
                continue
            gid = g["_gid"]
            kept.add(gid)
            c.execute(
                "INSERT INTO gaps(id,task_id,category_id,run_index,description,dimension,"
                "coverage_count,consistency,confidence,is_inference,note,ord) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (gid, task_id, t["category_id"], t["run_index"], g["description"],
                 g["dimension"], g["coverage"], g["consistency"], g["confidence"],
                 1 if g["is_inference"] else 0, g["note"], ordg),
            )
            for e in ev:
                c.execute(
                    "INSERT INTO gap_evidence(gap_id,doc_id,page,para,quote,context) "
                    "VALUES(?,?,?,?,?,?)",
                    (gid, e["doc_id"], e["page"], e["para"], e["quote"], e["context"]),
                )
            ordg += 1

        topic_n = 0
        for tp in topics:
            ev = []
            for e in tp["evidence"]:
                row = c.execute(
                    "SELECT text FROM docpages WHERE doc_id=? AND page=? AND para=?",
                    (e["doc_id"], e["page"], e["para"]),
                ).fetchone()
                if row and quote_on_page(e["quote"], row["text"]):
                    ev.append(e)
            if not ev:  # fallback: reuse a source-gap evidence
                for gid in tp["source_gap_ids"]:
                    er = c.execute(
                        "SELECT doc_id,page,para,quote,context FROM gap_evidence WHERE gap_id=? LIMIT 1",
                        (gid,),
                    ).fetchone()
                    if er:
                        ev = [dict(er)]
                        break
            if not ev:
                continue
            tpid = "tp" + uuid.uuid4().hex[:12]
            c.execute(
                "INSERT INTO topics(id,task_id,category_id,run_index,statement,source_gap_ids,"
                "innovation,feasibility,data_basis,ord,title_zh,title_en,research_question) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (tpid, task_id, t["category_id"], t["run_index"], tp["statement"],
                 json.dumps(tp["source_gap_ids"]), tp["innovation"],
                 json.dumps(tp["feasibility"], ensure_ascii=False), tp["data_basis"], topic_n,
                 tp.get("title_zh") or tp["statement"], tp.get("title_en") or "",
                 tp.get("research_question") or ""),
            )
            for e in ev:
                c.execute(
                    "INSERT INTO topic_evidence(topic_id,doc_id,page,para,quote,context) "
                    "VALUES(?,?,?,?,?,?)",
                    (tpid, e["doc_id"], e["page"], e["para"], e["quote"], e["context"]),
                )
            topic_n += 1
        return len(kept), topic_n


def _snapshot(task_id: str, t, meta: dict, doc_count: int, gap_count: int, topic_count: int) -> None:
    gaps = db.rows(
        "SELECT id,dimension,description,coverage_count,consistency,confidence,"
        "is_inference,note FROM gaps WHERE task_id=? ORDER BY ord",
        (task_id,),
    )
    gap_ev = db.rows(
        "SELECT gap_id,doc_id FROM gap_evidence e JOIN gaps g ON g.id=e.gap_id "
        "WHERE g.task_id=?", (task_id,),
    )
    topic_ev = db.rows(
        "SELECT e.doc_id FROM topic_evidence e JOIN topics t ON t.id=e.topic_id "
        "WHERE t.task_id=?", (task_id,),
    )
    ev_by_gap: dict[str, int] = {}
    for r in gap_ev:
        ev_by_gap[r["gap_id"]] = ev_by_gap.get(r["gap_id"], 0) + 1
    referenced = sorted({r["doc_id"] for r in gap_ev} | {r["doc_id"] for r in topic_ev})
    data = {
        "taskId": task_id,
        "runIndex": t["run_index"],
        "model": meta.get("model"),
        "provider": meta.get("provider"),
        "params": t["params"],
        "seed": t["seed"],
        "createdAt": db.now(),
        "docCount": doc_count,
        "gapCount": gap_count,
        "topicCount": topic_count,
        "stages": ["校验解析", "缺口生成", "选题推导", "完成"],
        "outputs": {
            "markdown": f"/api/export/{task_id}/md",
            "docx": f"/api/export/{task_id}/docx",
        },
        "evidence": {
            "adoptedGapEvidence": len(gap_ev),
            "adoptedTopicEvidence": len(topic_ev),
            "referencedDocIds": referenced,
            "allGrounded": True,  # 入库前均经 grounding 校验，失败项已丢弃
        },
        "gaps": [{
            "id": g["id"], "dimension": g["dimension"], "description": g["description"],
            "coverage": g["coverage_count"], "consistency": g["consistency"],
            "confidence": g["confidence"], "inference": bool(g["is_inference"]),
            "evidenceCount": ev_by_gap.get(g["id"], 0),
        } for g in gaps],
    }
    with db.conn() as c:
        c.execute(
            "INSERT INTO snapshots(id,task_id,data,created_at) VALUES(?,?,?,?)",
            (db.new_id("s"), task_id, json.dumps(data, ensure_ascii=False), db.now()),
        )


def _run(task_id: str) -> None:
    t0 = time.time()
    try:
        t = db.one("SELECT * FROM tasks WHERE id=?", (task_id,))
        _set(task_id, stage="校验解析", progress=10)
        ids = _descendants(t["category_id"])
        q = ",".join("?" * len(ids))
        docs = db.rows(
            f"SELECT id FROM documents WHERE category_id IN ({q}) AND parse_status='成功'",
            tuple(ids),
        )
        if not docs:
            _set(task_id, status="失败", stage="无可解析文献（请先导入并解析）",
                 progress=100, finished_at=db.now())
            return
        doc_ids = [d["id"] for d in docs]
        _set(task_id, stage="缺口生成", progress=35)
        items = _load_items(doc_ids)
        cards = _load_cards(doc_ids)
        provider = get_provider(t["provider"] or None)
        gaps, topics, meta = provider.generate(items, cards)
        _set(task_id, stage="选题推导", progress=70)
        gap_count, topic_count = _persist(task_id, t, gaps, topics)
        _snapshot(task_id, t, meta, len(doc_ids), gap_count, topic_count)
        _set(
            task_id,
            status="完成" if gap_count > 0 else "部分完成",
            stage="完成",
            progress=100,
            finished_at=db.now(),
            duration_ms=int((time.time() - t0) * 1000),
            gap_count=gap_count,
            topic_count=topic_count,
            doc_count=len(doc_ids),
            provider=meta.get("provider"),
        )
    except Exception as e:  # noqa: BLE001
        _set(task_id, status="失败", stage=f"错误：{e}", progress=100, finished_at=db.now())
