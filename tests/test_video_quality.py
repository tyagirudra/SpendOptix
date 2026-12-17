from fastapi.testclient import TestClient

from app.data import build
from app.main import app, filtered

def test_jiohotstar_ott_and_ctv_are_candidates_not_blanket_premium():
    rows = build()
    matches = [
        row for row in rows
        if "jiohotstar" in row["property_name"].lower()
    ]
    assert len(matches) == 2
    assert {row["type"] for row in matches} == {"OTT", "CTV"}
    assert all(row["video_quality_tier"] == "Candidate" for row in matches)
    by_type = {row["type"]: row for row in matches}
    assert by_type["OTT"]["video_quality"]["confidence"] == "Low"
    assert by_type["CTV"]["video_quality"]["confidence"] == "Low"
    assert all(
        row["video_quality"]["status"].startswith("Candidate")
        for row in matches
    )

def test_candidate_properties_are_not_marked_premium():
    rows = build()
    candidates = [
        row for row in rows
        if row["video_quality_tier"] == "Candidate"
    ]
    names = {row["property_name"] for row in candidates}
    assert len(candidates) == 5
    assert any("Plex" in name for name in names)
    assert any("Viki" in name for name in names)
    assert any("SAMSUNG" in name for name in names)
    assert any("JioHotstar" in name for name in names)

def test_every_record_has_video_quality_provenance():
    for row in build():
        quality = row["video_quality"]
        assert row["video_quality_tier"] in {
            "Premium", "Candidate", "Unverified"
        }
        assert quality["tier"] == row["video_quality_tier"]
        assert quality["status"]
        assert quality["method"]
        assert quality["confidence"]
        assert isinstance(quality["evidence"], list)

def test_premium_filter_returns_only_premium_records():
    results = filtered({"video_quality_tier": ["Premium"]})
    assert len(results) == 0
    assert all(
        row["video_quality_tier"] == "Premium"
        for row in results
    )

def test_candidate_filter_returns_only_candidates():
    results = filtered({"video_quality_tier": ["Candidate"]})
    assert len(results) == 5
    assert all(
        row["video_quality_tier"] == "Candidate"
        for row in results
    )

def test_video_quality_options_are_exposed():
    with TestClient(app) as client:
        response = client.get("/api/options")
        assert response.status_code == 200
        options = response.json()
        assert options["video_quality_tier"] == [
            "Premium", "Candidate", "Unverified"
        ]

def test_video_quality_api_filter():
    with TestClient(app) as client:
        response = client.get(
            "/api/inventory",
            params=[("video_quality_tier", "Premium")]
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["count"] == 0
        assert all(
            row["video_quality_tier"] == "Premium"
            for row in payload["items"]
        )

