from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import db
from ..schemas import CategoryIn
from ..services import results

router = APIRouter(prefix="/api/categories", tags=["categories"])


def _node_stats(cid: str) -> dict:
    d = db.one(
        "SELECT COUNT(*) AS c, "
        "COALESCE(SUM(CASE WHEN parse_status LIKE '成功%' THEN 1 ELSE 0 END),0) AS ok "
        "FROM documents WHERE category_id=?",
        (cid,),
    )
    t = results.latest_task(cid)
    return {
        "docCount": d["c"],
        "parseOk": d["ok"],
        "gapCount": t["gap_count"] if t else 0,
        "topicCount": t["topic_count"] if t else 0,
        "runIndex": t["run_index"] if t else 0,
        "taskStatus": t["status"] if t else "",
    }


def _flat() -> list[dict]:
    out = []
    for r in db.rows("SELECT * FROM categories ORDER BY ord, created_at"):
        n = {"id": r["id"], "name": r["name"], "parentId": r["parent_id"]}
        n.update(_node_stats(r["id"]))
        out.append(n)
    return out


@router.get("")
def list_tree():
    flat = _flat()
    by_id = {n["id"]: {**n, "children": []} for n in flat}
    roots: list[dict] = []
    for n in flat:
        node = by_id[n["id"]]
        pid = n["parentId"]
        if pid and pid in by_id:
            by_id[pid]["children"].append(node)
        else:
            roots.append(node)
    return {"tree": roots, "flat": flat}


@router.post("")
def create(body: CategoryIn):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "名称不能为空")
    if body.parent_id and not db.one("SELECT id FROM categories WHERE id=?", (body.parent_id,)):
        raise HTTPException(400, "父节点不存在")
    ord_ = db.one("SELECT COUNT(*) AS c FROM categories WHERE parent_id IS ?", (body.parent_id,))["c"]
    cid = db.new_id("c")
    with db.conn() as c:
        c.execute(
            "INSERT INTO categories(id,parent_id,name,ord,created_at) VALUES(?,?,?,?,?)",
            (cid, body.parent_id, name, ord_, db.now()),
        )
    return {"id": cid, "name": name, "parentId": body.parent_id}


@router.patch("/{cid}")
def rename(cid: str, body: CategoryIn):
    name = body.name.strip()
    if not db.one("SELECT id FROM categories WHERE id=?", (cid,)):
        raise HTTPException(404, "节点不存在")
    with db.conn() as c:
        c.execute("UPDATE categories SET name=? WHERE id=?", (name, cid))
    return {"id": cid, "name": name}


@router.delete("/{cid}")
def delete(cid: str):
    if not db.one("SELECT id FROM categories WHERE id=?", (cid,)):
        raise HTTPException(404, "节点不存在")
    if db.one("SELECT id FROM categories WHERE parent_id=? LIMIT 1", (cid,)):
        raise HTTPException(400, "存在子节点，请先删除子节点")
    if db.one("SELECT id FROM documents WHERE category_id=? LIMIT 1", (cid,)):
        raise HTTPException(400, "节点下存在文献，请先移除")
    with db.conn() as c:
        c.execute("DELETE FROM categories WHERE id=?", (cid,))
    return {"ok": True}
