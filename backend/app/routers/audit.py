from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException

from .. import db
from ..services.tasks import start_run

router = APIRouter(prefix="/api/audit", tags=["audit"])

_KEEP = ("model", "provider", "params", "seed", "docCount", "gapCount", "topicCount")


@router.get("/snapshots")
def list_snapshots(category_id: str | None = None):
    if category_id:
        rows = db.rows(
            "SELECT s.* FROM snapshots s JOIN tasks t ON t.id=s.task_id "
            "WHERE t.category_id=? ORDER BY s.created_at DESC",
            (category_id,),
        )
    else:
        rows = db.rows("SELECT * FROM snapshots ORDER BY created_at DESC")
    out = []
    for r in rows:
        d = json.loads(r["data"] or "{}")
        out.append({
            "id": r["id"], "taskId": r["task_id"], "createdAt": r["created_at"],
            **{k: d.get(k) for k in _KEEP},
        })
    return {"snapshots": out}


@router.get("/snapshots/{sid}")
def get_snapshot(sid: str):
    r = db.one("SELECT * FROM snapshots WHERE id=?", (sid,))
    if not r:
        raise HTTPException(404, "快照不存在")
    return json.loads(r["data"] or "{}")


@router.post("/rerun/{tid}")
def rerun(tid: str):
    t = db.one("SELECT * FROM tasks WHERE id=?", (tid,))
    if not t:
        raise HTTPException(404, "任务不存在")
    new_tid = start_run(t["category_id"], t["provider"] or None)
    nt = db.one("SELECT run_index FROM tasks WHERE id=?", (new_tid,))
    return {"taskId": new_tid, "runIndex": nt["run_index"], "fromTaskId": tid}
