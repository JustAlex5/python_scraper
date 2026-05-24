"""Tests for StartupNationCentral Finder auth helpers."""
import os
from unittest.mock import MagicMock, patch

import pytest
import responses

from sources import startup_nation

BASE = startup_nation.BASE_URL


@responses.activate
def test_login_returns_token():
    responses.add(
        responses.POST,
        startup_nation.LOGIN_URL,
        json={"message": "Login successful", "token": "1|abc123"},
        status=200,
    )
    token = startup_nation.login("user@example.com", "Secret123!")
    assert token == "1|abc123"


@responses.activate
def test_resolve_token_prefers_explicit_token():
    responses.add(responses.POST, startup_nation.LOGIN_URL, json={"token": "should-not-use"})
    token = startup_nation.resolve_token(token="manual-token", email="a@b.com", password="x")
    assert token == "manual-token"
    assert len(responses.calls) == 0


@responses.activate
def test_resolve_token_logs_in_with_email_password():
    responses.add(
        responses.POST,
        startup_nation.LOGIN_URL,
        json={"token": "1|from-login"},
        status=200,
    )
    token = startup_nation.resolve_token(email="user@example.com", password="pass")
    assert token == "1|from-login"


@responses.activate
def test_scrape_uses_login_when_no_token(monkeypatch):
    monkeypatch.delenv("FINDER_TOKEN", raising=False)
    responses.add(
        responses.POST,
        startup_nation.LOGIN_URL,
        json={"token": "1|auth"},
        status=200,
    )
    responses.add(
        responses.POST,
        startup_nation.API_STARTUPS,
        json={
            "startups": [{"name": "Acme", "slug": "acme", "country": "Israel"}],
            "total": 1,
        },
        status=200,
    )
    rows = startup_nation.scrape(email="u@example.com", password="pw", delay=0)
    assert len(rows) == 1
    assert rows[0]["name"] == "Acme"
    assert responses.calls[0].request.url == startup_nation.LOGIN_URL
    assert "Bearer 1|auth" in responses.calls[1].request.headers.get("Authorization", "")


def test_resolve_token_empty_without_credentials(monkeypatch):
    monkeypatch.delenv("FINDER_TOKEN", raising=False)
    monkeypatch.delenv("FINDER_EMAIL", raising=False)
    monkeypatch.delenv("FINDER_PASSWORD", raising=False)
    assert startup_nation.resolve_token() == ""


@patch("sources.startup_nation._login_via_playwright")
@responses.activate
def test_resolve_token_cloudflare_falls_back_to_playwright(mock_pw, monkeypatch):
    monkeypatch.delenv("FINDER_TOKEN", raising=False)
    responses.add(
        responses.POST,
        startup_nation.LOGIN_URL,
        body="Just a moment... cloudflare",
        status=403,
    )
    mock_pw.return_value = "browser-token"
    token = startup_nation.resolve_token(email="u@example.com", password="pw")
    assert token == "browser-token"
    mock_pw.assert_called_once()


@patch("sources.startup_nation._login_via_playwright")
def test_resolve_token_playwright_when_env_flag(mock_pw, monkeypatch):
    monkeypatch.setenv("FINDER_USE_PLAYWRIGHT_LOGIN", "1")
    mock_pw.return_value = "pw-token"
    token = startup_nation.resolve_token(email="u@example.com", password="pw")
    assert token == "pw-token"
    mock_pw.assert_called_once()
