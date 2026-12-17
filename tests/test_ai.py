import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.ai import MockAIProvider

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_mock_provider(monkeypatch):
    monkeypatch.setattr("app.main._ai_provider", MockAIProvider())


def test_ai_parse_campaign_brief():
    response = client.post("/api/ai/parse", json={
        "brief": "Reach women 25-34 in metros, Hindi and English, on premium video, under ₹250 CPM."
    })
    assert response.status_code == 200
    data = response.json()
    assert data["filters"]["gender"] == ["Female"]
    assert data["filters"]["age"] == ["25-34"]
    assert data["filters"]["geography"] == ["Top 8 metros"]
    assert set(data["filters"]["languages"]) == {"Hindi", "English"}
    assert data["filters"]["media_type"] == ["Video"]
    assert data["filters"]["video_quality_tier"] == ["Premium"]
    assert data["filters"]["cpm_max"] == 250
    assert data["requires_review"] is True


def test_ai_parse_empty_brief():
    response = client.post("/api/ai/parse", json={"brief": " "})
    assert response.json()["error"] == "Campaign brief is required."


def test_ai_parse_rejects_oversized_brief():
    response = client.post("/api/ai/parse", json={"brief": "x" * 3001})
    assert response.json()["error"]


def test_ai_analyze_preserves_zero_match_constraints():
    filters = {
        "gender": ["Female"],
        "age": ["25-34"],
        "geography": ["Top 8 metros"],
        "languages": ["Hindi", "English"],
        "media_type": ["Video"],
        "video_quality_tier": ["Premium"],
        "cpm_max": 250,
    }
    response = client.post("/api/ai/analyze", json={"filters": filters})
    assert response.status_code == 200
    data = response.json()
    assert data["match_count"] == 0
    assert data["filters"] == filters
    assert data["suggestions"]
    assert data["filters"]["video_quality_tier"] == ["Premium"]
    assert data["evidence_summary"]["verified_premium_inventory"] == 0
    assert data["evidence_summary"]["planning_eligible"] == 0
    assert len(data["property_diagnostics"]) == 30
    assert data["limitations"]


def test_evaluator_brief_keeps_requested_constraints_without_fabricated_match():
    brief = (
        "Reach women 25–34 in metros, Hindi and English, on premium video, "
        "under ₹250 CPM."
    )
    parsed = client.post("/api/ai/parse", json={"brief": brief}).json()
    filters = parsed["filters"]
    assert filters == {
        "media_type": ["Video"],
        "geography": ["Top 8 metros"],
        "languages": ["Hindi", "English"],
        "gender": ["Female"],
        "age": ["25-34"],
        "video_quality_tier": ["Premium"],
        "cpm_max": 250.0,
    }

    analysis = client.post("/api/ai/analyze", json={"filters": filters}).json()
    assert analysis["match_count"] == 0
    assert analysis["filters"] == filters
    assert analysis["evidence_summary"]["candidate_inventory"] == 5
    assert analysis["evidence_summary"]["verified_premium_inventory"] == 0
    assert len(analysis["property_diagnostics"]) == 30


def test_ai_analyze_rejects_unknown_filter_values():
    response = client.post("/api/ai/analyze", json={
        "filters": {"languages": ["Klingon"], "made_up_filter": ["x"]}
    })
    assert response.status_code == 200
    data = response.json()
    assert "languages" not in data["filters"]
    assert data["warnings"]
