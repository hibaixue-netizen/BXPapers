from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import db
from ..schemas import RunIn
from ..services import results
from ..services.tasks import start_run

router = APIRouter(prefix="/api", tags=["run"])


@router.post("/run")
def run(body: RunIn):
    try:
        tid = start_run(body.category_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    t = db.one("SELECT run_index FROM tasks WHERE id=?", (tid,))
    return {"taskId": tid, "runIndex": t["run_index"]}


@router.get("/run/{tid}")
def status(tid: str):
    t = db.one("SELECT * FROM tasks WHERE id=?", (tid,))
    if not t:
        raise HTTPException(404, "任务不存在")
    return results.task_dict(t)


@router.get("/results")
def latest(category_id: str):
    t = results.latest_task(category_id)
    if not t:
        return {"task": None, "gaps": [], "topics": []}
    return results.get_results(t["id"])


@router.get("/results/{tid}")
def by_id(tid: str):
    r = results.get_results(tid)
    if not r:
        raise HTTPException(404, "无结果")
    return r
