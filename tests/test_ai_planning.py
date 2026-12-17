from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_campaign_plan_excludes_unverified_inventory():
    response = client.post("/api/ai/plan", json={
        "budget_inr": 50000,
        "filters": {},
    })

    assert response.status_code == 200
    data = response.json()
    assert data["matching_source_records"] == 30
    assert data["match_count"] == 0
    assert data["allocations"] == []
    assert data["gross_eligible_audience"] is None
    assert data["total_allocated_inr"] == 0
    assert "Unverified records were not used" in data["reach_note"]


def test_campaign_plan_reconciles_budget_to_paise(monkeypatch):
    eligible_rows = [
        {
            "property_name": f"Property {index}",
            "cpm_inr": 120 + index,
            "cpm_quality_status": "Estimated",
            "planning_eligible": True,
            "advertising_eligibility": "Eligible",
            "audience_data_available": False,
            "audience_overlap_status": "Unknown",
        }
        for index in range(3)
    ]
    monkeypatch.setattr("app.main.filtered", lambda filters: eligible_rows)

    response = client.post("/api/ai/plan", json={
        "budget_inr": 100.01,
        "filters": {},
    })

    assert response.status_code == 200
    data = response.json()
    allocations = [row["budget_allocation_inr"] for row in data["allocations"]]
    assert len(allocations) == 3
    assert round(sum(allocations), 2) == data["budget_inr"] == 100.01
    assert data["total_allocated_inr"] == 100.01
    assert data["gross_eligible_audience"] is None


def test_campaign_plan_preserves_zero_match_premium_constraint():
    response = client.post("/api/ai/plan", json={
        "budget_inr": 50000,
        "filters": {"video_quality_tier": ["Premium"]},
    })

    data = response.json()
    assert data["match_count"] == 0
    assert data["allocations"] == []
    assert data["filters"]["video_quality_tier"] == ["Premium"]


def test_campaign_plan_rejects_zero_budget():
    response = client.post("/api/ai/plan", json={
        "budget_inr": 0,
        "filters": {},
    })
    assert response.json()["error"]


def test_campaign_plan_rejects_invalid_budget():
    response = client.post("/api/ai/plan", json={
        "budget_inr": "not-a-number",
        "filters": {},
    })
    assert response.json()["error"]
