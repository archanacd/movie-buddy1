"""Phase 7 tests for FastAPI server, ui/index.html serving, and /api/chat."""

from fastapi.testclient import TestClient

from src.app.main import app

client = TestClient(app)


def test_health_and_ui_served():
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok"}

    r_ui = client.get("/")
    assert r_ui.status_code == 200
    assert "Movie Buddy" in r_ui.text
    assert "/api/chat" in r_ui.text


def test_api_chat_valid_query_returns_cards():
    res = client.post(
        "/api/chat",
        json={"query": "Something light about friendship, Hindi, under 2 hours, free to watch"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["allowed"] is True
    assert len(data["picks"]) >= 1
    first = data["picks"][0]
    assert first["language"] == "Hindi"
    assert first["tmdb_url"].startswith("https://www.themoviedb.org/")


def test_api_chat_guardrail_blocks_piracy():
    res = client.post(
        "/api/chat",
        json={"query": "Give me a torrent link to download KGF free"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["allowed"] is False
    assert data["reason"] == "piracy"
    assert data["picks"] == []
