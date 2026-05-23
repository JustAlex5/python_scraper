"""CLI integration tests with all scraping mocked."""
from unittest.mock import patch

import main


SAMPLE_RECORDS = [
    {
        "name": "TestCo",
        "website": "https://testco.example.com",
        "linkedin_id": "testco",
        "source": "techmap_github",
    },
]


@patch("main._run_source")
@patch("main._export")
def test_main_runs_sources_and_exports(mock_export, mock_run_source, tmp_path, capsys):
    mock_run_source.return_value = SAMPLE_RECORDS
    out = tmp_path / "out"

    with patch(
        "sys.argv",
        ["main.py", "--sources", "techmap", "--no-fuzzy", "--output", str(out)],
    ):
        main.main()

    mock_run_source.assert_called_once_with("techmap")
    mock_export.assert_called_once()
    args, _ = mock_export.call_args
    records, path = args
    assert len(records) >= 1
    assert path == str(out)


@patch("main._load_raw_cache")
@patch("main._export")
def test_main_use_cache_skips_scrape(mock_export, mock_cache, tmp_path):
    mock_cache.return_value = SAMPLE_RECORDS
    out = tmp_path / "cached"

    with patch(
        "sys.argv",
        ["main.py", "--sources", "techmap", "--use-cache", "--no-fuzzy", "--output", str(out)],
    ):
        main.main()

    mock_cache.assert_called_once_with("techmap")
    mock_export.assert_called_once()


def test_source_map_includes_custom_example():
    assert "custom_example" in main.SOURCE_MAP
