from app.services.chunking import jaccard, sentences, tokens


def test_sentences_are_substrings():
    text = "A key limitation is that models degrade. This restricts deployment."
    for s in sentences(text):
        assert s in text


def test_tokens_mixed():
    tk = tokens("Transfer 迁移 transfer")
    assert "transfer" in tk
    assert any(len(t) == 2 for t in tk)  # CJK bigrams present


def test_jaccard_bounds():
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
    assert jaccard({"a"}, {"b"}) == 0.0
