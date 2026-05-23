"""Deduplication tests — pure logic, no I/O."""
from utils.dedup import _norm_domain, _norm_name, deduplicate


def test_norm_name_strips_suffixes():
    assert _norm_name("Acme Technologies Ltd") == "acme"


def test_norm_domain():
    assert _norm_domain("https://www.Example.COM/path") == "example.com"


def test_deduplicate_merges_by_linkedin_id():
    records = [
        {"name": "Foo Inc", "linkedin_id": "foo-inc", "website": "", "source": "a"},
        {"name": "Foo Incorporated", "linkedin_id": "foo-inc", "website": "https://foo.com", "source": "b"},
    ]
    result = deduplicate(records, fuzzy=False)
    assert len(result) == 1
    assert result[0]["website"] == "https://foo.com"
    assert "a" in result[0]["sources"]
    assert "b" in result[0]["sources"]


def test_deduplicate_merges_by_domain():
    records = [
        {"name": "Alpha", "website": "https://alpha.io", "source": "x"},
        {"name": "Alpha Ltd", "website": "http://www.alpha.io/about", "source": "y"},
    ]
    result = deduplicate(records, fuzzy=False)
    assert len(result) == 1


def test_deduplicate_fuzzy_merge():
    records = [
        {"name": "Wixcom Ltd", "website": "", "source": "s1"},
        {"name": "Wix.com", "website": "https://wix.com", "source": "s2"},
    ]
    result = deduplicate(records, fuzzy=True)
    assert len(result) == 1
