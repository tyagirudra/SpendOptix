import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEMO_INVENTORY_PATH = ROOT / "data" / "demo" / "inventory.json"
DEMO_LABEL = "SYNTHETIC DEMO DATA — NOT ACTUAL PUBLISHER METRICS"
DEMO_LIMITATIONS = [
    "Every audience, demographic, taxonomy, pricing, quality, and eligibility "
    "value is a fictional assumption for demonstrating the workflow.",
    "No value is a publisher quote, audience measurement, verified classification, "
    "or recommendation for real media buying.",
    "Audience overlap between demo records is unknown; do not sum audiences as "
    "unique reach.",
]


def demo_records() -> list[dict[str, Any]]:
    source = json.loads(DEMO_INVENTORY_PATH.read_text(encoding="utf-8"))
    if not isinstance(source, list):
        raise ValueError("Demo inventory must be a JSON list.")

    required = {
        "id", "property_name", "type", "platform", "media_type", "environment",
        "geography", "categories", "languages", "affinities", "cpm_inr",
        "floor_cpm_inr", "estimated_audience", "metro_share", "gender", "age",
        "income", "video_quality_tier", "advertising_eligibility",
    }
    rows = []
    seen_ids = set()
    for source_row in source:
        if not isinstance(source_row, dict) or not required.issubset(source_row):
            raise ValueError("Each demo record must contain all required fields.")
        if source_row["id"] in seen_ids:
            raise ValueError(f"Duplicate demo record id: {source_row['id']}")
        if (
            not isinstance(source_row["cpm_inr"], (int, float))
            or source_row["cpm_inr"] <= 0
            or not isinstance(source_row["floor_cpm_inr"], (int, float))
            or source_row["floor_cpm_inr"] <= 0
        ):
            raise ValueError(
                f"Demo record {source_row['id']} must have positive CPM values."
            )
        seen_ids.add(source_row["id"])

        row = dict(source_row)
        row.update({
            "data_model_version": 1,
            "source_record_id": source_row["id"],
            "canonical_property_id": source_row["id"],
            "canonical_property_name": source_row["property_name"],
            "parent_entity": None,
            "relationship_status": "Unknown",
            "relationship_reason": (
                "Fictional demo entity; cross-record audience overlap is unmeasured."
            ),
            "demo_mode": True,
            "demo_label": DEMO_LABEL,
            "demo_limitations": DEMO_LIMITATIONS,
            "monthly_users": None,
            "reported_monthly_users": None,
            "audience_metric_type": "Synthetic estimated audience",
            "audience_geography": "Illustrative national audience assumption",
            "audience_source": "Synthetic demo assumptions; no publisher source",
            "audience_as_of_date": None,
            "audience_confidence": "Synthetic only",
            "audience_status": "Synthetic assumption",
            "audience_methodology": (
                "Fictional values used only to demonstrate filter and budget "
                "workflows; not measured audience data."
            ),
            "audience_limitation": DEMO_LIMITATIONS[0],
            "audience_data_available": True,
            "audience_overlap_status": "Unknown",
            "cpm_quality_status": "Estimated",
            "cpm_quality_reason": "Synthetic assumption; not a quote.",
            "cpm_gross_net_status": "Synthetic assumption",
            "cpm_methodology": "Fictional CPM for this demo only; not a quote.",
            "floor_cpm_quality_status": "Estimated",
            "floor_cpm_methodology": (
                "Fictional floor CPM assumption for the demo only."
            ),
            "video_quality": {
                "tier": source_row["video_quality_tier"],
                "status": "Synthetic assumption",
                "method": "Fictional classification for the demo workflow only.",
                "confidence": "Synthetic only",
                "evidence": [],
            },
            "advertising_eligibility_reason": (
                "Fictional demo assumption; not real advertising approval."
            ),
            "planning_eligible": True,
            "data_quality_score": None,
            "data_quality_label": "Synthetic assumptions — not quality-scored",
            "data_quality_score_components": {},
            "data_quality_reasons": [
                "Synthetic records are not evaluated as real inventory."
            ],
            "data_limitations": DEMO_LIMITATIONS,
            "taxonomy_status": "Synthetic assumption",
            "taxonomy_limitation": DEMO_LIMITATIONS[0],
            "last_verified_date": None,
            "field_provenance": {
                field: {
                    "status": "Synthetic assumption",
                    "source": "data/demo/inventory.json",
                    "method": "Fictional illustrative value; not independently verified.",
                    "confidence": "Synthetic only",
                }
                for field in source_row
            },
        })
        rows.append(row)
    return rows
