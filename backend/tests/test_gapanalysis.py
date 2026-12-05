from app.services.gapanalysis import MAX_GAPS, generate


def _items(rows):
    return [
        {"doc_id": d, "doc_title": d, "page": 1, "para": i, "text": t}
        for i, (d, t) in enumerate(rows)
    ]


def test_cross_document_cluster_is_valid_not_inference():
    rows = [
        ("A", "Cross-lingual transfer under zero-shot settings is under-explored."),
        ("B", "Cross-lingual transfer in zero-shot settings is under-explored."),
    ]
    gaps = generate(_items(rows))
    assert len(gaps) == 1
    g = gaps[0]
    assert g["coverage"] == 2
    assert g["is_inference"] is False
    assert len(g["evidence"]) == 2
    assert all(e["quote"] in e["context"] for e in g["evidence"])
    assert "_gid" in g


def test_single_document_is_inference():
    rows = [("A", "A key limitation is that models degrade when domains differ.")]
    gaps = generate(_items(rows))
    assert len(gaps) == 1
    assert gaps[0]["coverage"] == 1
    assert gaps[0]["is_inference"] is True


def test_gap_count_capped_at_max():
    # 15 条仅共享关键词 limitation、其余词互不相交的独立句 → 聚成 15 簇，应被截断到上限
    rows = []
    for i in range(15):
        letter = chr(97 + i)  # a..o，保证各句唯一词不重复
        uniq = " ".join(p + letter for p in ["qa", "wb", "ec", "rd", "sf", "tg"])
        rows.append((f"D{i}", f"limitation {uniq}"))
    gaps = generate(_items(rows))
    assert len(gaps) == MAX_GAPS == 10
