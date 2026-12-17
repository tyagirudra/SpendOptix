from app.data import build
from app.main import filtered, calculate_filtered_reach, canonical_age


def test_inventory_integrity():
    rows = build()
    assert len(rows) == 30
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))
    assert len({row["canonical_property_id"] for row in rows}) == 26

    for row in rows:
        assert row["monthly_users"] > 0
        assert 0 < row["floor_cpm_inr"] <= row["cpm_inr"]
        assert row["audience_metric_type"] == "Unknown metric"
        assert row["audience_geography"] == "Unknown"
        assert row["gender"] is None
        assert row["age"] is None
        assert row["income"] is None
        assert row["metro_share"] is None
        assert row["audience_data_available"] is False
        assert row["planning_eligible"] is False
        assert row["provenance"]["audience"]["status"] == "Unverified"


def test_source_rows_are_auditable_and_related_entities_are_not_collapsed():
    rows = build()
    assert len({row["source_record_id"] for row in rows}) == 30
    for entity_id in ("jiohotstar", "zee5", "jiotv-plus", "aajtak"):
        related = [row for row in rows if row["canonical_property_id"] == entity_id]
        assert len(related) == 2
        assert all(row["relationship_status"] == "Potential overlap" for row in related)
        assert all(row["audience_overlap_status"] == "Potential overlap" for row in related)
    movie_ark = next(row for row in rows if row["property_name"].startswith("MovieArk"))
    tcl = next(row for row in rows if row["property_name"] == "TCL CHANNEL")
    assert movie_ark["canonical_property_id"] != tcl["canonical_property_id"]
    assert movie_ark["relationship_status"] == tcl["relationship_status"] == "Unknown"


def test_all_reported_audience_values_remain_unverified():
    rows = build()
    assert all(row["reported_monthly_users"] == row["monthly_users"] for row in rows)
    assert all(row["audience_status"] == "Unverified" for row in rows)
    assert all(row["audience_as_of_date"] is None for row in rows)

def test_cpm_max_excludes_outliers():
    rows = filtered({"cpm_max": 249.99})
    assert all(row["cpm_inr"] < 250 for row in rows)
    assert not any(row["property_name"] == "SAMSUNG TV PLUS" for row in rows)
    assert not any("Plex" in row["property_name"] for row in rows)

def test_cpm_max_includes_valid_properties():
    rows = filtered({"cpm_max": 250})
    assert any(row["property_name"] == "Xiaomi TV+: Watch Live TV" for row in rows)

def test_cpm_min():
    rows = filtered({"cpm_min": 100})
    assert all(row["cpm_inr"] >= 100 for row in rows)

def test_floor_max_is_independent():
    rows = filtered({"floor_max": 100})
    assert all(row["floor_cpm_inr"] <= 100 for row in rows)

def test_floor_and_rate_card_filters_combine_with_and():
    rows = filtered({"cpm_max": 250, "floor_max": 120})
    assert all(row["cpm_inr"] <= 250 for row in rows)
    assert all(row["floor_cpm_inr"] <= 120 for row in rows)

def test_environment_multi_select_uses_or():
    rows = filtered({"environment": ["OTT", "CTV"]})
    assert len(rows) == 20
    assert {row["type"] for row in rows} == {"OTT", "CTV"}

def test_different_filters_use_and():
    rows = filtered({
        "environment": ["OTT"],
        "video_quality_tier": ["Candidate"],
    })
    assert rows
    assert all(row["type"] == "OTT" for row in rows)
    assert all(row["video_quality_tier"] == "Candidate" for row in rows)

def test_gender_filter():
    assert filtered({"gender": ["Female"]}) == []

def test_age_filter():
    assert filtered({"age": ["25-34"]}) == []

def test_legacy_age_labels_are_accepted():
    assert canonical_age("25–34") == "25-34"
    assert canonical_age("25—34") == "25-34"

def test_affinity_filter():
    assert filtered({"affinity": ["Cricket fans"]}) == []

def test_filtered_reach_applies_all_selected_marginals():
    row = next(r for r in build() if r["id"] == "jiohotstar-ott")
    reach = calculate_filtered_reach(
        row,
        geography=["Top 8 metros"],
        gender=["Female"],
        age=["25-34"],
    )
    assert reach is None

def test_national_reach_does_not_apply_metro_share():
    row = next(r for r in build() if r["id"] == "jiohotstar-ott")
    reach = calculate_filtered_reach(
        row,
        geography=["National"],
        gender=["Female"],
        age=["25-34"],
    )
    assert reach is None

def test_income_filter():
    assert filtered({"income": ["Premium"]}) == []


def test_no_record_is_advertising_eligible_or_high_confidence():
    assert filtered({"advertising_eligibility": ["Eligible"]}) == []
    assert filtered({"data_confidence": ["High data confidence"]}) == []


def test_repeated_cpm_cluster_is_flagged_without_changing_source_values():
    rows = build()
    flagged = [row for row in rows if row["cpm_inr"] == 70]
    assert len(flagged) == 8
    assert all(row["cpm_quality_status"] == "Outlier" for row in flagged)
    assert all(row["cpm_inr"] == 70 for row in flagged)
    assert len(filtered({"cpm_quality_status": ["Outlier"]})) == 8

def test_empty_filter_returns_all_records():
    assert len(filtered({})) == 30

def test_no_match_returns_empty_list():
    assert filtered({"languages": ["Odia"], "cpm_min": 10000}) == []
