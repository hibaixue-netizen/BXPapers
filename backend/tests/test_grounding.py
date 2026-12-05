from app.services.grounding import quote_on_page


def test_exact_substring():
    assert quote_on_page("models degrade", "Models degrade when domains differ.")


def test_case_and_whitespace_insensitive():
    assert quote_on_page("models   degrade", "Models\ndegrade when domains differ.")


def test_not_substring_rejected():
    assert not quote_on_page("models fall apart", "Models degrade when domains differ.")
