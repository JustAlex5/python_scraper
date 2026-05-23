import io
import json
import zipfile
from unittest.mock import MagicMock

from sources import techmap_github


def _minimal_techmap_zip(company_id: str, company_data: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        path = f"techmap-main/companies/{company_id}.json"
        zf.writestr(path, json.dumps(company_data))
    return buf.getvalue()


def test_parse_company(load_json):
    data = load_json("techmap_company.json")
    out = techmap_github._parse_company(data, "123456789")
    assert out["name"] == "Fixture Techmap Co"
    assert out["category"] == "FinTech"
    assert out["city"] == "Tel Aviv"
    assert out["company_reg_id"] == "123456789"


def test_scrape_via_zip_mocked(load_json):
    data = load_json("techmap_company.json")
    zip_bytes = _minimal_techmap_zip("123456789", data)

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.iter_content = lambda chunk_size: [zip_bytes]

    session = MagicMock()
    session.get.return_value = mock_resp

    companies = techmap_github._scrape_via_zip(session)
    assert len(companies) == 1
    assert companies[0]["linkedin_id"] == "fixture-techmap"
