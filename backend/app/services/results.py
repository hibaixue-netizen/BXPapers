from __future__ import annotations

import json

from .. import db


def task_dict(t) -> dict:
    return {
        "id": t["id"],
        "name": t["name"],
        "categoryId": t["category_id"],
        "runIndex": t["run_index"],
        "status": t["status"],
        "stage": t["stage"],
        "progress": t["progress"],
        "startedAt": t["started_at"],
        "finishedAt": t["finished_at"],
        "durationMs": t["duration_ms"],
        "provider": t["provider"],
        "seed": t["seed"],
        "params": t["params"],
        "docCount": t["doc_count"],
        "gapCount": t["gap_count"],
        "topicCount": t["topic_count"],
    }


def _evidence(table: str, key: str, ids: list[str]) -> dict[str, list[dict]]:
    if not ids:
        return {}
    q = ",".join("?" * len(ids))
    sql = (
        f"SELECT e.*, d.title AS doc_title FROM {table} e "
        f"LEFT JOIN documents d ON d.id = e.doc_id WHERE e.{key} IN ({q})"
    )
    out: dict[str, list[dict]] = {}
    for r in db.rows(sql, tuple(ids)):
        out.setdefault(r[key], []).append({
            "docId": r["doc_id"],
            "docTitle": r["doc_title"] or "",
            "page": r["page"],
            "para": r["para"],
            "quote": r["quote"],
            "context": r["context"],
        })
    return out


def get_results(task_id: str) -> dict | None:
    t = db.one("SELECT * FROM tasks WHERE id=?", (task_id,))
    if not t:
        return None
    grs = db.rows("SELECT * FROM gaps WHERE task_id=? ORDER BY ord", (task_id,))
    ge = _evidence("gap_evidence", "gap_id", [r["id"] for r in grs])
    gaps = [{
        "id": r["id"],
        "description": r["description"],
        "dimension": r["dimension"],
        "coverage": r["coverage_count"],
        "consistency": r["consistency"],
        "confidence": r["confidence"],
        "inference": bool(r["is_inference"]),
        "note": r["note"],
        "evidence": ge.get(r["id"], []),
    } for r in grs]
    trs = db.rows("SELECT * FROM topics WHERE task_id=? ORDER BY ord", (task_id,))
    te = _evidence("topic_evidence", "topic_id", [r["id"] for r in trs])
    topics = [{
        "id": r["id"],
        "statement": r["statement"],
        "titleZh": r["title_zh"] or r["statement"],
        "titleEn": r["title_en"] or "",
        "researchQuestion": r["research_question"] or "",
        "sourceGapIds": json.loads(r["source_gap_ids"] or "[]"),
        "innovation": r["innovation"],
        "feasibility": json.loads(r["feasibility"] or "{}"),
        "dataBasis": r["data_basis"],
        "evidence": te.get(r["id"], []),
    } for r in trs]
    return {"task": task_dict(t), "gaps": gaps, "topics": topics}


def latest_task(category_id: str):
    return db.one(
        "SELECT * FROM tasks WHERE category_id=? AND status IN ('完成','部分完成') "
        "ORDER BY run_index DESC LIMIT 1",
        (category_id,),
    )


def _valid_rate(task_id: str) -> str:
    rv = db.rows(
        "SELECT r.decision FROM reviews r JOIN gaps g ON g.id=r.target_id AND r.target_type='gap' "
        "WHERE g.task_id=?",
        (task_id,),
    )
    if not rv:
        return "—"
    return f"{round(sum(1 for x in rv if x['decision'] == '有效') / len(rv) * 100)}%"


def dashboard(n: int = 3) -> dict:
    total = db.one("SELECT COUNT(*) AS c FROM tasks")["c"]
    ts = db.rows("SELECT * FROM tasks ORDER BY rowid DESC LIMIT ?", (n,))
    recent = []
    for t in ts:
        cat = db.one("SELECT name FROM categories WHERE id=?", (t["category_id"],))
        recent.append({
            "taskId": t["id"],
            "name": t["name"],
            "categoryId": t["category_id"],
            "categoryName": cat["name"] if cat else "",
            "runIndex": t["run_index"],
            "startedAt": t["started_at"],
            "finishedAt": t["finished_at"],
            "durationMs": t["duration_ms"],
            "docCount": t["doc_count"],
            "gapCount": t["gap_count"],
            "topicCount": t["topic_count"],
            "validRate": _valid_rate(t["id"]),
            "status": t["status"],
        })
    return {"recent": recent, "total": total}
