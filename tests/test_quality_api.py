import csv
import io
import json
from copy import deepcopy

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_initial_page_labels_are_evidence_accurate_before_javascript():
    response = client.get("/")

    assert response.status_code == 200
    assert "Loading inventory…" in response.text
    assert "Supplied count (not MAU) ↓" in response.text
    assert "Verified combined reach" in response.text
    assert "30 supplied records" not in response.text
    assert "<strong>30</strong>" not in response.text
    assert "Loading inventoryâ€¦" not in response.text
    assert "India MAU ↓" not in response.text


def test_health_and_inventory_report_source_and_canonical_counts():
    health = client.get("/api/health").json()
    inventory = client.get("/api/inventory").json()

    assert health["records"] == inventory["source_record_count"] == 30
    assert health["canonical_properties"] == inventory["canonical_property_count"] == 26
    assert inventory["count"] == 30
    assert inventory["planning_eligible_count"] == 0
    assert inventory["average_cpm"] is None
    assert inventory["combined_reach"] is None
    assert all("monthly_users" in row for row in inventory["items"])


def test_eligibility_and_data_confidence_filters_are_exposed():
    eligibility = client.get(
        "/api/inventory",
        params={"advertising_eligibility": "Eligible"},
    ).json()
    confidence = client.get(
        "/api/inventory",
        params={"data_confidence": "Insufficient evidence"},
    ).json()

    assert eligibility["count"] == 0
    assert confidence["count"] == 30
    assert all(
        row["advertising_eligibility"] == "Unverified"
        for row in confidence["items"]
    )


def test_exploratory_candidates_are_separate_from_filtered_planning_results():
    params = [
        ("gender", "Female"),
        ("age", "25-34"),
        ("geography", "Top 8 metros"),
        ("languages", "Hindi"),
        ("languages", "English"),
        ("media_type", "Video"),
        ("video_quality_tier", "Premium"),
        ("cpm_max", "250"),
    ]
    before = client.get("/api/inventory", params=params).json()
    candidates = client.get("/api/candidates")
    after = client.get("/api/inventory", params=params).json()

    assert candidates.status_code == 200
    data = candidates.json()
    assert data["mode"] == "exploratory_candidate_inventory"
    assert data["exploratory"] is True
    assert data["count"] == data["source_record_count"] == 30
    assert data["canonical_property_count"] == 26
    assert "30 source records represent 26 candidate entities" in data["entity_note"]
    assert len({row["source_record_id"] for row in data["items"]}) == 30
    assert all(row["exploratory_candidate"] for row in data["items"])
    assert all(not row["planning_eligible"] for row in data["items"])
    assert all(row["exploratory_limitations"] for row in data["items"])
    assert all(
        {"Known from source", "Estimated", "Unverified", "Unknown"}.issubset(
            {entry["status"] for entry in row["exploratory_evidence"]}
        )
        for row in data["items"]
    )
    assert "not verified campaign matches" in data["warning"].lower()
    assert "not been relaxed" in data["warning"].lower()
    assert before["count"] == before["planning_eligible_count"] == 0
    assert after["count"] == after["planning_eligible_count"] == 0
    assert before["items"] == after["items"]


def test_exploratory_relevance_uses_filters_and_evidence_statuses():
    response = client.get(
        "/api/candidates",
        params=[
            ("cpm_max", "80"),
            ("gender", "Female"),
            ("video_quality_tier", "Premium"),
        ],
    )

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 30
    assert data["filters_used_for_relevance"] == {
        "gender": ["Female"],
        "video_quality_tier": ["Premium"],
        "cpm_max": 80.0,
    }

    within_cap = [
        row for row in data["items"]
        if row["cpm_inr"] <= 80
    ]
    above_cap = [
        row for row in data["items"]
        if row["cpm_inr"] > 80
    ]
    assert within_cap and above_cap
    assert all(
        "CPM within requested cap — pricing unverified"
        in row["exploratory_relevance"]
        for row in within_cap
    )
    assert all(
        any("CPM above requested cap" in label
            for label in row["exploratory_relevance"])
        for row in above_cap
    )

    video_candidates = [
        row for row in data["items"]
        if row["video_quality_tier"] == "Candidate"
    ]
    assert video_candidates
    assert all(
        "Potential video candidate — premium status unverified"
        in row["exploratory_relevance"]
        for row in video_candidates
    )
    assert all(
        "Potential video candidate — premium status unverified"
        not in row["exploratory_relevance"]
        for row in data["items"]
        if row["video_quality_tier"] != "Candidate"
    )
    assert all(
        "Insufficient evidence to assess relevance"
        in row["exploratory_relevance"]
        for row in data["items"]
    )
    ott_rows = [row for row in data["items"] if row["type"] == "OTT"]
    assert ott_rows
    assert all(
        "Potential OTT candidate — audience unverified"
        in row["exploratory_relevance"]
        for row in ott_rows
    )

    related = [
        row for row in data["items"]
        if row["relationship_status"] == "Potential overlap"
    ]
    assert related
    assert all(
        "Potential related inventory — overlap unmeasured"
        in row["exploratory_relevance"]
        for row in related
    )
    assert all(
        "Potential overlap" in {
            entry["status"] for entry in row["exploratory_evidence"]
        }
        for row in related
    )


def test_exploratory_sorting_is_numeric_and_supports_all_requested_keys():
    for sort_by, field in (
        ("supplied_cpm", "cpm_inr"),
        ("estimated_floor_cpm", "floor_cpm_inr"),
    ):
        ascending = client.get(
            "/api/candidates",
            params={"sort_by": sort_by, "sort_direction": "asc"},
        ).json()["items"]
        descending = client.get(
            "/api/candidates",
            params={"sort_by": sort_by, "sort_direction": "desc"},
        ).json()["items"]
        ascending_values = [row[field] for row in ascending if row[field] is not None]
        descending_values = [row[field] for row in descending if row[field] is not None]
        assert ascending_values == sorted(ascending_values)
        assert descending_values == sorted(descending_values, reverse=True)

    for sort_by in (
        "property_name", "inventory_type", "exploratory_relevance",
    ):
        response = client.get(
            "/api/candidates",
            params={"sort_by": sort_by},
        )
        assert response.status_code == 200
        assert response.json()["sort_by"] == sort_by


def test_exploratory_numeric_sort_keeps_unknown_values_last(monkeypatch):
    from app.data import build

    source_rows = build()
    source_rows[0]["cpm_inr"] = None
    monkeypatch.setattr("app.main.records", lambda: source_rows)

    response = client.get(
        "/api/candidates",
        params={"sort_by": "supplied_cpm", "sort_direction": "asc"},
    )

    assert response.status_code == 200
    values = [row["cpm_inr"] for row in response.json()["items"]]
    assert values[-1] is None
    assert values[:-1] == sorted(values[:-1])


def test_exploratory_endpoint_does_not_mutate_loaded_records(monkeypatch):
    from app.data import build

    source_rows = build()
    snapshot = deepcopy(source_rows)
    monkeypatch.setattr("app.main.records", lambda: source_rows)

    response = client.get("/api/candidates")

    assert response.status_code == 200
    assert source_rows == snapshot
    assert all("exploratory_candidate" not in row for row in source_rows)


def test_zero_match_reasons_do_not_relax_requested_filters():
    response = client.get(
        "/api/inventory",
        params=[
            ("video_quality_tier", "Premium"),
            ("gender", "Female"),
        ],
    )
    payload = response.json()

    assert response.status_code == 200
    assert payload["count"] == 0
    assert any("audience segment data is unavailable" in reason.lower()
               for reason in payload["no_match_explanation"])
    assert any("no verified premium" in reason.lower()
               for reason in payload["no_match_explanation"])


def test_zero_results_summary_counts_gaps_and_preserves_requested_filters():
    params = [
        ("gender", "Female"),
        ("age", "25-34"),
        ("geography", "Top 8 metros"),
        ("languages", "Hindi"),
        ("video_quality_tier", "Premium"),
    ]

    payload = client.get("/api/inventory", params=params).json()
    summary = payload["zero_results"]
    gaps = {gap["field"]: gap for gap in summary["evidence_gaps"]}

    assert payload["count"] == 0
    assert summary["source_records_evaluated"] == 30
    assert summary["matching_source_records"] == 0
    assert summary["planning_eligible_matches"] == 0
    assert summary["records_excluded_from_planning"] == 0
    assert summary["records_not_planning_eligible_in_source"] == 30
    assert summary["records_with_missing_filter_evidence"] == 30
    assert summary["filters_used"] == {
        "gender": ["Female"],
        "age": ["25-34"],
        "geography": ["Top 8 metros"],
        "languages": ["Hindi"],
        "video_quality_tier": ["Premium"],
    }
    assert {"gender", "age", "video_quality_tier"}.issubset(gaps)
    assert {"advertising_eligibility", "cpm_quality_status"}.issubset(gaps)
    assert any(
        "CPM pricing status" in reason
        for item in summary["exclusion_diagnostics"]
        for reason in item["reasons"]
    )
    assert all(
        0 <= gap["missing_evidence_record_count"] <= 30
        for gap in gaps.values()
    )
    assert "overlap" in summary["counts_note"].lower()


def test_zero_results_separates_supplied_cpm_mismatch_from_quote_evidence():
    summary = client.get(
        "/api/inventory",
        params={"cpm_max": 80},
    ).json()["zero_results"]
    gaps = {gap["field"]: gap for gap in summary["evidence_gaps"]}

    assert summary["records_with_known_filter_mismatch"] > 0
    assert "cpm_quality_status" in gaps
    assert gaps["cpm_quality_status"]["missing_evidence_record_count"] == summary[
        "matching_source_records"
    ]
    assert "not verified" in summary["counts_note"].lower()


def test_supported_numeric_sort_keys_do_not_fail():
    for sort in (
        "reach", "cpm", "floor", "users", "male", "female",
        "age_25_34", "premium",
    ):
        response = client.get(
            "/api/inventory",
            params={"sort": sort, "direction": "asc"},
        )
        assert response.status_code == 200
        assert response.json()["count"] == 30


def test_csv_export_preserves_provenance_and_quality_flags():
    response = client.get("/api/export")
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.text)))

    assert len(rows) == 30
    assert {
        "source_record_id",
        "canonical_property_id",
        "audience_metric_type",
        "advertising_eligibility",
        "data_quality_score",
        "field_provenance",
    }.issubset(rows[0])
    assert len({row["source_record_id"] for row in rows}) == 30
    assert all(
        "monthly_users" in json.loads(row["field_provenance"])
        for row in rows
    )
