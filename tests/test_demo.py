import csv
import io

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

DEMO_FILTERS = [
    ("environment", "OTT"),
    ("environment", "CTV"),
    ("media_type", "Video"),
    ("geography", "Top 8 metros"),
    ("languages", "Hindi"),
    ("languages", "English"),
    ("gender", "Female"),
    ("age", "25-34"),
    ("video_quality_tier", "Premium"),
    ("cpm_max", "250"),
]
DEMO_FILTERS_PAYLOAD = {
    "environment": ["OTT", "CTV"],
    "media_type": ["Video"],
    "geography": ["Top 8 metros"],
    "languages": ["Hindi", "English"],
    "gender": ["Female"],
    "age": ["25-34"],
    "video_quality_tier": ["Premium"],
    "cpm_max": 250,
}


def test_demo_inventory_is_separate_from_real_inventory():
    real_before = client.get("/api/inventory").json()
    real_plan_before = client.post(
        "/api/ai/plan",
        json={"budget_inr": 50000, "filters": {}},
    ).json()

    demo = client.get("/api/demo/inventory").json()
    client.post(
        "/api/demo/plan",
        json={"budget_inr": 50000, "filters": {}},
    )
    real_after = client.get("/api/inventory").json()
    real_plan_after = client.post(
        "/api/ai/plan",
        json={"budget_inr": 50000, "filters": {}},
    ).json()

    assert demo["demo_mode"] is True
    assert demo["demo_record_count"] == 6
    assert len(demo["items"]) == 6
    assert all(item["demo_mode"] is True for item in demo["items"])
    assert all("synthetic" in item["demo_label"].lower() for item in demo["items"])
    assert real_before == real_after
    assert real_plan_before == real_plan_after
    assert real_after["count"] == 30
    assert real_after["planning_eligible_count"] == 0


def test_demo_inventory_applies_filters_without_relaxing_them():
    response = client.get("/api/demo/inventory", params=DEMO_FILTERS)

    assert response.status_code == 200
    data = response.json()
    assert data["filters"]["environment"] == ["OTT", "CTV"]
    assert data["filters"]["video_quality_tier"] == ["Premium"]
    assert data["demo_match_count"] == 3
    assert all(item["environment"][0] in {"OTT", "CTV"} for item in data["items"])


def test_demo_cpm_cap_and_numeric_sorting_use_numeric_values():
    capped = client.get(
        "/api/demo/inventory",
        params={"cpm_max": 180},
    ).json()
    ascending = client.get(
        "/api/demo/inventory",
        params={"sort_by": "cpm", "sort_direction": "asc"},
    ).json()["items"]
    descending = client.get(
        "/api/demo/inventory",
        params={"sort_by": "cpm", "sort_direction": "desc"},
    ).json()["items"]

    assert capped["count"] == 1
    assert all(row["cpm_inr"] <= 180 for row in capped["items"])
    ascending_values = [row["cpm_inr"] for row in ascending]
    descending_values = [row["cpm_inr"] for row in descending]
    assert ascending_values == sorted(ascending_values)
    assert descending_values == sorted(descending_values, reverse=True)


def test_demo_plan_does_not_relax_filters_when_there_are_no_matches():
    filters = {"platform": ["Android"], "environment": ["CTV"]}
    response = client.post(
        "/api/demo/plan",
        json={"budget_inr": 50000, "filters": filters},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["match_count"] == 0
    assert result["matching_source_records"] == 0
    assert result["filters"] == filters
    assert result["allocations"] == []
    assert result["total_allocated_inr"] == 0


def test_demo_analyze_uses_only_demo_records_and_withholds_unique_reach():
    response = client.post(
        "/api/demo/analyze",
        json={"filters": DEMO_FILTERS_PAYLOAD},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["demo_mode"] is True
    assert result["match_count"] == 3
    assert result["planning_eligible_count"] == 3
    assert result["reach_type"] == "Unavailable"
    assert "fictional" in result["insight"].lower()
    assert client.get("/api/inventory").json()["count"] == 30


def test_demo_ott_and_ctv_are_reviewably_interpreted_as_environments():
    from app.main import normalize_demo_intent

    filters, assumptions = normalize_demo_intent(
        "Prioritize OTT and CTV environments.",
        {"environment": ["OTT", "CTV"], "platform": ["CTV/Smart TV"]},
    )

    assert filters["environment"] == ["OTT", "CTV"]
    assert "platform" not in filters
    assert assumptions and "review" in assumptions[0].lower()


def test_demo_sample_brief_keeps_ott_and_ctv_as_requested_environments(monkeypatch):
    from app.ai import MockAIProvider

    monkeypatch.setattr("app.main._ai_provider", MockAIProvider())
    response = client.post(
        "/api/ai/parse",
        json={
            "scope": "demo",
            "brief": (
                "Reach women aged 25–34 in metro cities across India, using "
                "Hindi and English premium video inventory, with a maximum "
                "CPM of ₹250. Prioritize OTT and CTV environments."
            ),
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["filters"]["environment"] == ["OTT", "CTV"]
    assert "platform" not in result["filters"]
    assert result["filters"]["cpm_max"] == 250
    assert result["requires_review"] is True
    assert any("review this assumption" in item.lower() for item in result["assumptions"])


def test_demo_plan_is_labeled_and_never_reports_unique_reach():
    response = client.post(
        "/api/demo/plan",
        json={"budget_inr": 50000, "filters": DEMO_FILTERS_PAYLOAD},
    )

    assert response.status_code == 200
    plan = response.json()
    assert plan["demo_mode"] is True
    assert "synthetic" in plan["demo_label"].lower()
    assert plan["estimated_unique_reach"] is None
    assert plan["total_budget_inr"] == 50000
    assert plan["total_estimated_impressions"] > 0
    assert len(plan["allocations"]) == 3
    assert all(item["estimated_impressions"] > 0 for item in plan["allocations"])
    assert "overlap is unmeasured" in plan["reach_note"].lower()


def test_demo_export_contains_synthetic_label_and_only_filtered_rows():
    response = client.get(
        "/api/demo/export",
        params=DEMO_FILTERS,
    )

    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 3
    assert all("synthetic" in row["demo_label"].lower() for row in rows)
    assert all(row["demo_mode"].lower() == "true" for row in rows)
