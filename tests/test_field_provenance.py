from app.data import build


def test_every_record_has_field_level_provenance():
    required = {
        "property_name", "type", "cpm_inr", "monthly_users",
        "data_model_version", "id", "source_record_id", "brand_key",
        "platform", "media_type", "environment", "geography",
        "categories", "languages", "gender", "age", "income",
        "metro_share", "affinities", "floor_cpm_inr",
        "video_quality_tier", "canonical_property_id",
        "audience_metric_type", "audience_geography",
        "audience_source", "audience_as_of_date",
        "audience_status", "audience_overlap_status",
        "advertising_eligibility", "advertising_eligibility_reason",
        "cpm_quality_status", "cpm_gross_net_status",
        "floor_cpm_quality_status", "data_quality_score",
        "data_quality_score_components", "data_quality_label",
        "planning_eligible", "last_verified_date",
    }

    for row in build():
        provenance = row["field_provenance"]
        assert required.issubset(provenance.keys())

        for field in required:
            metadata = provenance[field]
            assert metadata["status"]
            assert metadata["method"]
            assert metadata["confidence"]
            assert metadata["source"]
            assert metadata["limitations"]


def test_supplied_fields_are_marked_provided():
    for row in build():
        provenance = row["field_provenance"]

        for field in ("property_name", "type", "cpm_inr", "monthly_users"):
            assert provenance[field]["status"] == "Provided"
        assert provenance["property_name"]["confidence"] == "High"
        assert provenance["type"]["confidence"] == "High"
        assert provenance["cpm_inr"]["confidence"] == "Unknown"
        assert provenance["monthly_users"]["confidence"] == "Unknown"


def test_unsupported_audience_fields_are_unverified_and_unavailable():
    for row in build():
        provenance = row["field_provenance"]

        for field in ("gender", "age", "income", "metro_share"):
            assert provenance[field]["status"] == "Unverified"
            assert row[field] is None
        assert row["audience_data_available"] is False
        assert row["audience_status"] == "Unverified"


def test_floor_cpm_is_not_misrepresented_as_verified():
    for row in build():
        metadata = row["field_provenance"]["floor_cpm_inr"]
        assert metadata["status"] == "Estimated"
        assert metadata["confidence"] == "Low"
        assert "Not a publisher-confirmed floor" in metadata["limitations"]


def test_data_quality_score_has_explained_weighted_components():
    for row in build():
        components = row["data_quality_score_components"]
        assert sum(part["max"] for part in components.values()) == 100
        assert row["data_quality_score"] == sum(
            part["score"] for part in components.values()
        )
        assert row["data_quality_label"] == "Insufficient evidence"
        assert all(part["reason"] for part in components.values())
