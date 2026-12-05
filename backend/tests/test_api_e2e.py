import time

from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def _seed_doc(doc_id: str, category_id: str, title: str, paras: list[str]) -> None:
    with db.conn() as c:
        c.execute(
            "INSERT INTO documents(id,category_id,title,parse_status,anchorable,"
            "has_text_layer,size,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (doc_id, category_id, title, "成功", 1, 1, 0, db.now()),
        )
        for i, text in enumerate(paras):
            c.execute(
                "INSERT INTO docpages(doc_id,page,para,text) VALUES(?,?,?,?)",
                (doc_id, 1, i, text),
            )
        c.execute(
            "INSERT INTO cards(doc_id,research_question,method,data,conclusion,limitations) "
            "VALUES(?,?,?,?,?,?)",
            (doc_id, "研究问题", "方法", "XNLI benchmark", "结论", "局限"),
        )


def test_full_pipeline_grounding_and_export():
    cid = client.post("/api/categories", json={"name": "E2E-单元测试方向"}).json()["id"]
    _seed_doc("dA", cid, "DocA", [
        "Cross-lingual transfer under zero-shot settings is under-explored.",
        "A key limitation is that models degrade when domains differ.",
    ])
    _seed_doc("dB", cid, "DocB", [
        "Cross-lingual transfer in zero-shot settings is under-explored.",
        "A major limitation is that models degrade when domains differ.",
    ])

    r = client.post("/api/run", json={"category_id": cid})
    assert r.status_code == 200
    tid = r.json()["taskId"]
    assert r.json()["runIndex"] == 1

    status = {}
    for _ in range(80):
        status = client.get(f"/api/run/{tid}").json()
        if status["status"] in ("完成", "部分完成", "失败"):
            break
        time.sleep(0.1)
    assert status["status"] == "完成"

    res = client.get(f"/api/results/{tid}").json()
    valid = [g for g in res["gaps"] if not g["inference"]]
    assert len(valid) >= 2
    assert all(g["coverage"] >= 2 for g in valid)
    assert len(res["topics"]) >= 3

    # Every evidence quote must be a whitespace-insensitive substring of stored page text.
    checked = 0
    for obj in res["gaps"] + res["topics"]:
        for e in obj["evidence"]:
            row = db.one(
                "SELECT text FROM docpages WHERE doc_id=? AND page=? AND para=?",
                (e["docId"], e["page"], e["para"]),
            )
            assert row is not None
            q = "".join(e["quote"].split())
            p = "".join(row["text"].split())
            assert q in p
            checked += 1
    assert checked > 0

    assert client.get(f"/api/export/{tid}/md").status_code == 200
    assert client.get(f"/api/export/{tid}/docx").status_code == 200
    assert client.get("/api/dashboard").json()["total"] >= 1
