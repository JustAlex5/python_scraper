"""Custom source template — uses mocked HTTP, never real network."""
from unittest.mock import MagicMock

from sources import custom_example


def test_parse_item_maps_fields():
    raw = {
        "company": "Mapped Co",
        "url": "https://mapped.example.com",
        "sector": "HealthTech",
        "linkedin": "mapped-co",
    }
    out = custom_example._parse_item(raw)
    assert out["name"] == "Mapped Co"
    assert out["website"] == "https://mapped.example.com"
    assert out["category"] == "HealthTech"
    assert out["source"] == "custom_example"


def test_scrape_uses_mocked_session(load_json):
    payload = load_json("custom_source.json")
    mock_resp = MagicMock()
    mock_resp.json.return_value = payload
    mock_resp.raise_for_status = MagicMock()

    session = MagicMock()
    session.get.return_value = mock_resp

    companies = custom_example.scrape(url="https://fake.test/data.json", session=session)
    assert len(companies) == 2
    assert companies[0]["name"] == "Acme Labs"
    session.get.assert_called_once_with("https://fake.test/data.json", timeout=60)


def test_extract_items_wrapped_and_list():
    assert len(custom_example._extract_items({"data": [{"name": "X"}]})) == 1
    assert len(custom_example._extract_items([{"name": "Y"}])) == 1


def test_scrape_skips_empty_names(load_json):
    payload = {"companies": [{"name": ""}, {"name": "Valid"}]}
    mock_resp = MagicMock()
    mock_resp.json.return_value = payload
    mock_resp.raise_for_status = MagicMock()
    session = MagicMock()
    session.get.return_value = mock_resp

    companies = custom_example.scrape(url="https://fake.test/x", session=session)
    assert len(companies) == 1
    assert companies[0]["name"] == "Valid"
