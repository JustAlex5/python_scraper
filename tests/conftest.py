"""Shared fixtures. pytest.ini enables --disable-socket so tests cannot hit the internet."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def load_json(fixtures_dir):
    def _load(name: str):
        with open(fixtures_dir / name, encoding="utf-8") as f:
            return json.load(f)

    return _load
