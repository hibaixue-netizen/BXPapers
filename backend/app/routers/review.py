from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import config, db
from ..schemas import ReviewIn

router = APIRouter(prefix="/api", tags=["review"])


@router.post("/review")
def save(body: ReviewIn):
    if body.target_type not in ("gap", "topic"):
        raise HTTPException(400, "target_type 非法")
    if body.decision not in ("有效", "无效", "存疑"):
        raise HTTPException(400, "decision 非法")
    comment = (body.comment or "").strip()[:config.REVIEW_COMMENT_MAX]
    key = f"{body.target_type}:{body.target_id}"
    with db.conn() as c:
        c.execute(
            "INSERT INTO reviews(key,target_id,target_type,decision,score,comment,updated_at) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET "
            "decision=excluded.decision, score=excluded.score, comment=excluded.comment, "
            "updated_at=excluded.updated_at",
            (key, body.target_id, body.target_type, body.decision, body.score, comment, db.now()),
        )
    return {"key": key, "decision": body.decision, "score": body.score, "comment": comment}


@router.get("/review")
def get(target_id: str):
    r = db.one("SELECT * FROM reviews WHERE target_id=?", (target_id,))
    if not r:
        return {"review": None}
    return {"review": {
        "decision": r["decision"], "score": r["score"],
        "comment": r["comment"], "updatedAt": r["updated_at"],
    }}


@router.get("/reviews")
def by_task(task_id: str):
    ids = {r["id"] for r in db.rows("SELECT id FROM gaps WHERE task_id=?", (task_id,))}
    ids |= {r["id"] for r in db.rows("SELECT id FROM topics WHERE task_id=?", (task_id,))}
    if not ids:
        return {"reviews": {}}
    q = ",".join("?" * len(ids))
    rv = db.rows(f"SELECT * FROM reviews WHERE target_id IN ({q})", tuple(ids))
    return {"reviews": {
        x["target_id"]: {"decision": x["decision"], "score": x["score"], "comment": x["comment"]}
        for x in rv
    }}
