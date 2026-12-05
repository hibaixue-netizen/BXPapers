from __future__ import annotations

import os
import re

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .. import config, db
from ..schemas import MetaIn
from ..services.index import BM25
from ..services.ingest import parse_document
from ..services.tasks import _descendants

router = APIRouter(prefix="/api", tags=["documents"])


def _parse_store(doc) -> dict:
    doc_id = doc["id"]
    path = doc["file_path"]
    try:
        parsed = parse_document(path)
    except Exception as e:  # noqa: BLE001
        with db.conn() as c:
            c.execute(
                "UPDATE documents SET parse_status='失败', parse_error=? WHERE id=?",
                (str(e)[:300], doc_id),
            )
        return {"id": doc_id, "parseStatus": "失败", "error": str(e)[:300]}

    ok = parsed["anchorable"]
    status = "成功" if ok else "失败(无文本层)"
    err = None if ok else "扫描版/无可解析文本层，需 OCR（M0 暂不支持）"
    with db.conn() as c:
        c.execute("DELETE FROM docpages WHERE doc_id=?", (doc_id,))
        c.execute("DELETE FROM cards WHERE doc_id=?", (doc_id,))
        for pg in parsed["pages"]:
            for i, text in enumerate(pg["paragraphs"]):
                c.execute(
                    "INSERT INTO docpages(doc_id,page,para,text) VALUES(?,?,?,?)",
                    (doc_id, pg["page"], i, text),
                )
        card = parsed["card"]
        c.execute(
            "INSERT INTO cards(doc_id,research_question,method,data,conclusion,limitations) "
            "VALUES(?,?,?,?,?,?)",
            (doc_id, card["research_question"], card["method"], card["data"],
             card["conclusion"], card["limitations"]),
        )
        c.execute(
            "UPDATE documents SET parse_status=?, parse_error=?, has_text_layer=?, "
            "anchorable=?, lang=? WHERE id=?",
            (status, err, int(parsed["has_text_layer"]), int(parsed["anchorable"]),
             parsed["lang"], doc_id),
        )
    return {
        "id": doc_id,
        "parseStatus": status,
        "pages": len(parsed["pages"]),
        "anchorable": parsed["anchorable"],
        "lang": parsed["lang"],
    }


@router.post("/documents/upload")
async def upload(category_id: str = Form(...), files: list[UploadFile] = File(...)):
    if not db.one("SELECT id FROM categories WHERE id=?", (category_id,)):
        raise HTTPException(400, "节点不存在")
    existing = db.one("SELECT COUNT(*) AS c FROM documents WHERE category_id=?", (category_id,))["c"]
    if existing + len(files) > config.MAX_DOCS_PER_NODE:
        raise HTTPException(
            400, f"单节点上限 {config.MAX_DOCS_PER_NODE} 篇，当前已有 {existing} 篇"
        )
    created: list[dict] = []
    skipped: list[dict] = []
    for f in files:
        data = await f.read()
        title = (f.filename or "untitled").rsplit(".", 1)[0]
        size = len(data)
        if db.one(
            "SELECT id FROM documents WHERE category_id=? AND title=? AND size=?",
            (category_id, title, size),
        ):
            skipped.append({"title": title, "reason": "重复文献已跳过"})
            continue
        did = db.new_id("d")
        path = str(config.FILES_DIR / f"{did}.pdf")
        with open(path, "wb") as fh:
            fh.write(data)
        with db.conn() as c:
            c.execute(
                "INSERT INTO documents(id,category_id,title,file_path,parse_status,size,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (did, category_id, title, path, "待解析", size, db.now()),
            )
        created.append({"id": did, "title": title, "size": size})
    return {"created": created, "skipped": skipped}


@router.get("/documents")
def list_docs(category_id: str):
    rows = db.rows(
        "SELECT * FROM documents WHERE category_id=? ORDER BY created_at", (category_id,)
    )
    return {
        "documents": [{
            "id": r["id"], "title": r["title"], "authors": r["authors"], "year": r["year"],
            "venue": r["venue"], "lang": r["lang"], "parseStatus": r["parse_status"],
            "parseError": r["parse_error"], "anchorable": bool(r["anchorable"]),
            "size": r["size"],
        } for r in rows]
    }


@router.post("/documents/{did}/parse")
def parse_one(did: str):
    doc = db.one("SELECT * FROM documents WHERE id=?", (did,))
    if not doc:
        raise HTTPException(404, "文献不存在")
    if not doc["file_path"] or not os.path.exists(doc["file_path"]):
        raise HTTPException(400, "文献缺少可用 PDF 文件（仅元数据条目无法解析）")
    return _parse_store(doc)


@router.post("/documents/parse-batch")
def parse_batch(body: dict):
    cid = body.get("category_id")
    if not cid:
        raise HTTPException(400, "缺少 category_id")
    ids = _descendants(cid)
    q = ",".join("?" * len(ids))
    docs = db.rows(
        f"SELECT * FROM documents WHERE category_id IN ({q}) "
        f"AND parse_status NOT LIKE '成功%'",
        tuple(ids),
    )
    parsed = failed = 0
    for d in docs:
        if not d["file_path"] or not os.path.exists(d["file_path"]):
            failed += 1
            continue
        r = _parse_store(d)
        if r.get("parseStatus") == "成功":
            parsed += 1
        else:
            failed += 1
    return {"parsed": parsed, "failed": failed, "total": len(docs)}


@router.get("/documents/{did}/fulltext")
def fulltext(did: str):
    doc = db.one("SELECT * FROM documents WHERE id=?", (did,))
    if not doc:
        raise HTTPException(404, "文献不存在")
    rows = db.rows(
        "SELECT page,para,text FROM docpages WHERE doc_id=? ORDER BY page,para", (did,)
    )
    pages: dict[int, list[str]] = {}
    for r in rows:
        pages.setdefault(r["page"], []).append(r["text"])
    return {
        "id": did, "title": doc["title"],
        "pages": [{"page": p, "paragraphs": t} for p, t in sorted(pages.items())],
    }


@router.get("/evidence")
def evidence(category_id: str, q: str = "", k: int = 6):
    ids = [r["id"] for r in db.rows(
        "SELECT id FROM documents WHERE category_id=? AND parse_status LIKE '成功%'", (category_id,)
    )]
    if not ids:
        return {"snippets": []}
    qs = ",".join("?" * len(ids))
    items = db.rows(
        f"SELECT p.doc_id,p.page,p.para,p.text,d.title FROM docpages p "
        f"JOIN documents d ON d.id=p.doc_id WHERE p.doc_id IN ({qs})",
        tuple(ids),
    )
    docs = [{
        "doc_id": r["doc_id"], "doc_title": r["title"], "page": r["page"],
        "para": r["para"], "text": r["text"],
    } for r in items]
    if not q.strip():
        return {"snippets": [{
            "docId": d["doc_id"], "docTitle": d["doc_title"], "page": d["page"],
            "para": d["para"], "quote": d["text"][:160],
        } for d in docs[:k]]}
    hits = BM25(docs).search(q, k)
    return {"snippets": [{
        "docId": h["doc_id"], "docTitle": h["doc_title"], "page": h["page"],
        "para": h["para"], "quote": h["text"][:200], "score": h["score"],
    } for h in hits]}


def _parse_meta(text: str) -> list[dict]:
    out: list[dict] = []
    if re.search(r"^TY\s+-", text, re.M):  # RIS
        cur: dict = {}
        for line in text.splitlines():
            m = re.match(r"^([A-Z][A-Z0-9])\s+-\s?(.*)$", line)
            if not m:
                continue
            tag, val = m.group(1), m.group(2).strip()
            if tag == "TY":
                if cur.get("title"):
                    out.append(cur)
                cur = {}
            elif tag in ("TI", "T1"):
                cur["title"] = val
            elif tag in ("AU", "A1"):
                cur["authors"] = (cur.get("authors", "") + "; " + val).strip("; ")
            elif tag in ("PY", "Y1"):
                y = re.findall(r"\d{4}", val)
                if y:
                    cur["year"] = int(y[0])
            elif tag in ("JO", "T2", "JA"):
                cur["venue"] = val
            elif tag == "DO":
                cur["doi"] = val
            elif tag == "ER":
                if cur.get("title"):
                    out.append(cur)
                cur = {}
        if cur.get("title"):
            out.append(cur)
        return out
    for m in re.finditer(r"@\w+\s*\{[^,]*,(.*?)\n\}", text, re.S):  # BibTeX
        fields = {
            fm.group(1).lower(): re.sub(r"\s+", " ", fm.group(2)).strip()
            for fm in re.finditer(r"(\w+)\s*=\s*[{\"](.*?)[}\"],?\s*\n", m.group(1), re.S)
        }
        if not fields:
            continue
        y = re.findall(r"\d{4}", fields.get("year", ""))
        out.append({
            "title": fields.get("title", "未命名"),
            "authors": fields.get("author", ""),
            "year": int(y[0]) if y else None,
            "venue": fields.get("journal") or fields.get("booktitle") or "",
            "doi": fields.get("doi", ""),
        })
    if out:
        return out
    # Fallback: DOI-per-line list or one-title-per-line free text.
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        entry = {"title": s, "authors": "", "year": None, "venue": "", "doi": ""}
        if re.match(r"^10\.\d{4,9}/\S+$", s):
            entry["doi"] = s
        out.append(entry)
    return out


@router.post("/documents/meta")
def import_meta(body: MetaIn):
    if not db.one("SELECT id FROM categories WHERE id=?", (body.category_id,)):
        raise HTTPException(400, "节点不存在")
    created = []
    for e in _parse_meta(body.text):
        did = db.new_id("d")
        with db.conn() as c:
            c.execute(
                "INSERT INTO documents(id,category_id,title,authors,year,venue,doi,"
                "parse_status,size,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (did, body.category_id, e.get("title", "未命名"), e.get("authors", ""),
                 e.get("year"), e.get("venue", ""), e.get("doi", ""), "仅元数据", 0, db.now()),
            )
        created.append({"id": did, "title": e.get("title", "未命名")})
    return {"created": created}


@router.delete("/documents/{did}")
def delete_doc(did: str):
    doc = db.one("SELECT * FROM documents WHERE id=?", (did,))
    if not doc:
        raise HTTPException(404, "文献不存在")
    with db.conn() as c:
        c.execute("DELETE FROM docpages WHERE doc_id=?", (did,))
        c.execute("DELETE FROM cards WHERE doc_id=?", (did,))
        c.execute("DELETE FROM documents WHERE id=?", (did,))
    try:
        if doc["file_path"] and os.path.exists(doc["file_path"]):
            os.remove(doc["file_path"])
    except OSError:
        pass
    return {"ok": True}
