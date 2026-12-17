from __future__ import annotations

import csv
import io
import json
import math
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from .data import build, OUT
from .demo_data import DEMO_LABEL, DEMO_LIMITATIONS, demo_records

ROOT = Path(__file__).resolve().parents[1]

app = FastAPI(
    title="SpendOptix Inventory Explorer",
    version="2.0.0",
    description="Transparent Indian digital advertising inventory discovery",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/static",
    StaticFiles(directory=ROOT / "app" / "static"),
    name="static",
)


def records():
    if not OUT.exists():
        build()
    rows = json.loads(OUT.read_text(encoding="utf-8"))
    if any(row.get("data_model_version") != 2 for row in rows):
        return build()
    return rows


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def canonical_age(value):
    return str(value).replace("–", "-").replace("—", "-")


def calculate_filtered_reach(record, geography=None, gender=None,
                              age=None, income=None):
    if (
        not record.get("audience_data_available")
        or record.get("monthly_users") is None
    ):
        return None

    share = 1.0

    if geography and "Top 8 metros" in geography:
        metro_share = record.get("metro_share")
        if metro_share is None:
            return None
        share *= metro_share

    for field, selected in (
        ("gender", gender),
        ("age", age),
        ("income", income),
    ):
        if selected:
            distribution = record.get(field)
            if not isinstance(distribution, dict):
                return None
            selected_values = [
                distribution.get(
                    canonical_age(value) if field == "age" else value, 0
                )
                for value in selected
            ]
            share *= sum(selected_values) / 100

    return max(1, round(record["monthly_users"] * share))


def matches_record(record: dict[str, Any], filters: dict[str, Any]) -> bool:
    for field, selected in filters.items():
        values = as_list(selected)
        if not values:
            continue

        if field in ("cpm_min", "cpm_max", "floor_min", "floor_max"):
            field_name = "cpm_inr" if field.startswith("cpm_") else "floor_cpm_inr"
            number = record.get(field_name)
            if number is None:
                return False
            bound = float(values[0])
            if field.endswith("_min") and number < bound:
                return False
            if field.endswith("_max") and number > bound:
                return False
            continue

        if field in ("gender", "age", "income"):
            distribution = record.get(field)
            if not isinstance(distribution, dict):
                return False
            if field == "age":
                values = [canonical_age(value) for value in values]
            if not any(distribution.get(value, 0) > 0 for value in values):
                return False
            continue

        if field in ("affinity", "affinities"):
            if not set(values).intersection(record.get("affinities") or []):
                return False
            continue

        if field in ("video_quality_tier", "inventory_quality_tier"):
            if record.get("video_quality_tier") not in values:
                return False
            continue

        if field == "advertising_eligibility":
            if record.get(field) not in values:
                return False
            continue

        if field == "cpm_quality_status":
            if record.get(field) not in values:
                return False
            continue

        if field in ("data_confidence", "data_quality_label"):
            if record.get("data_quality_label") not in values:
                return False
            continue

        if field in (
            "platform", "media_type", "environment", "geography",
            "categories", "languages",
        ):
            if not set(values).intersection(record.get(field) or []):
                return False

    return True


def filtered(filters: dict[str, Any]):
    return [record for record in records() if matches_record(record, filters)]


def is_planning_eligible(record: dict[str, Any]) -> bool:
    return bool(
        record.get("planning_eligible")
        and record.get("advertising_eligibility") in ("Eligible", "Conditional")
        and record.get("cpm_quality_status") in ("Verified", "Estimated")
        and record.get("cpm_inr") is not None
        and record["cpm_inr"] > 0
    )


def property_diagnostics(filters: dict[str, Any]) -> list[dict[str, Any]]:
    diagnostics = []
    for record in records():
        reasons = []
        for field, selected in filters.items():
            values = as_list(selected)
            if not values:
                continue
            if field in ("gender", "age", "income") and not record.get(
                "audience_data_available"
            ):
                reasons.append(
                    f"{field.title()} targeting cannot be verified; audience "
                    "segment data is unavailable."
                )
            elif field in ("geography", "languages", "categories", "platform",
                           "media_type") and record.get("taxonomy_status") == "Unverified":
                if not set(values).intersection(record.get(field) or []):
                    reasons.append(
                        f"{field.replace('_', ' ').title()} does not match "
                        "the requested value or is unknown in the source."
                    )
            elif not matches_record(record, {field: selected}):
                reasons.append(
                    f"No supported {field.replace('_', ' ')} match for "
                    f"{', '.join(map(str, values))}."
                )

        advertising_status = record.get("advertising_eligibility", "Unknown")
        if advertising_status not in ("Eligible", "Conditional"):
            reasons.append(
                f"Advertising eligibility is {advertising_status}; this "
                "record is not planning-eligible."
            )
        pricing_status = record.get("cpm_quality_status", "Unknown")
        if (
            pricing_status not in ("Verified", "Estimated")
            or record.get("cpm_inr") is None
            or record.get("cpm_inr") <= 0
        ):
            reasons.append(
                f"CPM pricing status is {pricing_status}; the supplied amount "
                "is not supported for planning."
            )
        if not record.get("audience_data_available"):
            reasons.append(
                "Measured audience data is unavailable; the supplied count "
                "cannot be reported as reach."
            )
        diagnostics.append({
            "id": record["id"],
            "source_record_id": record["source_record_id"],
            "property_name": record["property_name"],
            "canonical_property_id": record["canonical_property_id"],
            "matched_filters": matches_record(record, filters),
            "planning_eligible": is_planning_eligible(record),
            "video_quality_tier": record["video_quality_tier"],
            "advertising_eligibility": record["advertising_eligibility"],
            "reasons": list(dict.fromkeys(reasons)),
        })
    return diagnostics


def no_match_explanation(filters: dict[str, Any]) -> list[str]:
    reasons = []
    if any(field in filters for field in ("gender", "age", "income")):
        reasons.append(
            "Audience segment data is unavailable, so demographic requirements "
            "cannot be substantiated."
        )
    if any(field in filters for field in (
        "platform", "media_type", "geography", "categories", "languages",
    )):
        reasons.append(
            "The source contains no verified platform, format, geography, "
            "category, or language values for the requested selection."
        )
    if filters.get("video_quality_tier") == ["Premium"]:
        reasons.append(
            "There are no verified Premium records. Candidate or Unverified "
            "inventory has not been substituted."
        )
    if filters.get("advertising_eligibility") == ["Eligible"]:
        reasons.append(
            "No record has verified Eligible advertising status."
        )
    if any(field in filters for field in (
        "cpm_min", "cpm_max", "floor_min", "floor_max",
    )):
        reasons.append(
            "The selected CPM or floor CPM bounds exclude all remaining source rows."
        )
    if not reasons:
        reasons.append(
            "No source records satisfy every selected constraint. "
            "No filter has been relaxed automatically."
        )
    return reasons


EVIDENCE_GAP_DETAILS = {
    "platform": (
        "Platform taxonomy is absent or unverified.",
        "A dated, source-supported platform taxonomy.",
    ),
    "media_type": (
        "Media-format taxonomy is absent or unverified.",
        "Source evidence for the requested ad format.",
    ),
    "environment": (
        "Inventory environment labels are absent or unverified.",
        "Source-supported OTT, CTV, app, or web placement taxonomy.",
    ),
    "geography": (
        "Geography is absent or unverified.",
        "A dated audience or inventory geography definition.",
    ),
    "categories": (
        "Content-category taxonomy is absent or unverified.",
        "Source-supported content classification.",
    ),
    "languages": (
        "Language data is absent or unverified.",
        "Source-supported language availability.",
    ),
    "affinity": (
        "Audience affinity data is absent or unverified.",
        "Measured, dated audience-affinity data.",
    ),
    "gender": (
        "Audience gender distributions are unavailable or unverified.",
        "Measured, dated audience distributions for the selected segment.",
    ),
    "age": (
        "Audience age distributions are unavailable or unverified.",
        "Measured, dated audience distributions for the selected segment.",
    ),
    "income": (
        "Audience income distributions are unavailable or unverified.",
        "Measured, dated audience distributions for the selected segment.",
    ),
    "video_quality_tier": (
        "Premium classification is not established by the available evidence.",
        "Placement-level evidence supporting the requested quality tier.",
    ),
    "cpm_quality_status": (
        "CPM pricing evidence is not verified or supported.",
        "A current, dated publisher quote with gross/net basis.",
    ),
    "advertising_eligibility": (
        "Advertising eligibility is absent or unverified.",
        "Current property-specific availability and suitability confirmation.",
    ),
    "data_confidence": (
        "The requested data-confidence classification cannot be substantiated.",
        "Documented source and methodology for the requested confidence level.",
    ),
    "cpm_min": (
        "A supplied CPM value is not a verified quote.",
        "A current publisher quote and its gross/net basis.",
    ),
    "cpm_max": (
        "A supplied CPM value is not a verified quote.",
        "A current publisher quote and its gross/net basis.",
    ),
    "floor_min": (
        "The supplied floor CPM is estimated, not publisher-confirmed.",
        "A current publisher-confirmed floor and its buying conditions.",
    ),
    "floor_max": (
        "The supplied floor CPM is estimated, not publisher-confirmed.",
        "A current publisher-confirmed floor and its buying conditions.",
    ),
}


def filter_evidence_state(
    record: dict[str, Any], field: str, selected: Any
) -> str:
    values = as_list(selected)
    if not values:
        return "match"

    if field in ("gender", "age", "income"):
        distribution = record.get(field)
        if (
            not record.get("audience_data_available")
            or not isinstance(distribution, dict)
        ):
            return "unknown"
        if field == "age":
            values = [canonical_age(value) for value in values]
        return (
            "match"
            if any(distribution.get(value, 0) > 0 for value in values)
            else "mismatch"
        )

    if field in ("cpm_min", "cpm_max", "floor_min", "floor_max"):
        amount = record.get(
            "cpm_inr" if field.startswith("cpm_") else "floor_cpm_inr"
        )
        if amount is None:
            return "unknown"
        bound = float(values[0])
        mismatches = (
            amount < bound if field.endswith("_min") else amount > bound
        )
        return "mismatch" if mismatches else "match"

    if field in (
        "platform", "media_type", "environment", "geography",
        "categories", "languages",
    ):
        if record.get("taxonomy_status") != "Verified":
            return "unknown"
        available = record.get(field) or []
        if not available or "Unknown" in available:
            return "unknown"
        return (
            "match" if set(values).intersection(available) else "mismatch"
        )

    if field == "affinity":
        available = record.get("affinities") or []
        if not available:
            return "unknown"
        return (
            "match" if set(values).intersection(available) else "mismatch"
        )

    if field in ("video_quality_tier", "inventory_quality_tier"):
        if record.get("video_quality_tier") != "Premium":
            return "unknown"
        return (
            "match"
            if record.get("video_quality_tier") in values
            else "mismatch"
        )

    if field == "advertising_eligibility":
        if record.get("advertising_eligibility") == "Unverified":
            return "unknown"
        return (
            "match"
            if record.get("advertising_eligibility") in values
            else "mismatch"
        )

    if field == "cpm_quality_status":
        if record.get("cpm_quality_status") == "Unverified":
            return "unknown"
        return (
            "match" if record.get("cpm_quality_status") in values
            else "mismatch"
        )

    if field == "data_confidence":
        if not record.get("data_quality_label"):
            return "unknown"
        return (
            "match" if record.get("data_quality_label") in values
            else "mismatch"
        )

    return (
        "match" if matches_record(record, {field: values}) else "mismatch"
    )


def zero_results_summary(
    all_rows: list[dict[str, Any]],
    matching_rows: list[dict[str, Any]],
    eligible_rows: list[dict[str, Any]],
    filters: dict[str, Any],
) -> dict[str, Any]:
    missing_ids = set()
    mismatch_ids = set()
    evidence_gaps = []

    for field, selected in filters.items():
        states = [
            (row, filter_evidence_state(row, field, selected))
            for row in all_rows
        ]
        missing_rows = [row for row, state in states if state == "unknown"]
        missing_ids.update(row["source_record_id"] for row in missing_rows)
        mismatch_ids.update(
            row["source_record_id"]
            for row, state in states if state == "mismatch"
        )
        if missing_rows:
            explanation, unlocks = EVIDENCE_GAP_DETAILS.get(
                field,
                (
                    "Required evidence for this filter is unavailable.",
                    "Source-supported evidence for the selected value.",
                ),
            )
            evidence_gaps.append({
                "field": field,
                "label": field.replace("_", " ").title(),
                "missing_evidence_record_count": len(missing_rows),
                "scope": "all_source_records",
                "explanation": explanation,
                "evidence_needed": unlocks,
            })

    core_rows = matching_rows or all_rows
    if not eligible_rows:
        existing_gap_fields = {
            gap["field"] for gap in evidence_gaps
        }
        advertising_gaps = [
            row for row in core_rows
            if row.get("advertising_eligibility")
            not in ("Eligible", "Conditional")
        ]
        if advertising_gaps and "advertising_eligibility" not in existing_gap_fields:
            evidence_gaps.append({
                "field": "advertising_eligibility",
                "label": "Advertising eligibility",
                "missing_evidence_record_count": len(advertising_gaps),
                "scope": (
                    "matching_source_records" if matching_rows
                    else "all_source_records"
                ),
                "explanation": (
                    "No current property-specific advertising eligibility "
                    "evidence supports planning."
                ),
                "evidence_needed": EVIDENCE_GAP_DETAILS[
                    "advertising_eligibility"
                ][1],
            })
        pricing_gaps = [
            row for row in core_rows
            if row.get("cpm_quality_status") not in ("Verified", "Estimated")
            or row.get("cpm_inr") is None
            or row.get("cpm_inr") <= 0
        ]
        if pricing_gaps and "cpm_quality_status" not in existing_gap_fields:
            evidence_gaps.append({
                "field": "cpm_quality_status",
                "label": "Supported CPM",
                "missing_evidence_record_count": len(pricing_gaps),
                "scope": (
                    "matching_source_records" if matching_rows
                    else "all_source_records"
                ),
                "explanation": (
                    "The matching records do not have a supported positive CPM "
                    "for planning."
                ),
                "evidence_needed": EVIDENCE_GAP_DETAILS[
                    "cpm_quality_status"
                ][1],
            })
        audience_gaps = [
            row for row in core_rows
            if not row.get("audience_data_available")
            or row.get("audience_status") != "Verified"
        ]
        if audience_gaps:
            evidence_gaps.append({
                "field": "audience_metric",
                "label": "Measured audience",
                "missing_evidence_record_count": len(audience_gaps),
                "scope": (
                    "matching_source_records" if matching_rows
                    else "all_source_records"
                ),
                "explanation": (
                    "Audience reach cannot be reported from the supplied "
                    "counts or unverified segments."
                ),
                "evidence_needed": (
                    "A dated audience metric with geography and methodology; "
                    "this is required to report reach, not a CPM-only allocation."
                ),
            })

    return {
        "source_records_evaluated": len(all_rows),
        "matching_source_records": len(matching_rows),
        "planning_eligible_matches": len(eligible_rows),
        "records_excluded_from_planning": len(matching_rows) - len(eligible_rows),
        "records_not_planning_eligible_in_source": sum(
            not is_planning_eligible(row) for row in all_rows
        ),
        "records_with_known_filter_mismatch": len(mismatch_ids),
        "records_with_missing_filter_evidence": len(missing_ids),
        "filters_used": deepcopy(filters),
        "evidence_gaps": evidence_gaps,
        "counts_note": (
            "Evidence-gap counts may overlap with source-value mismatches on "
            "other fields. Source labels and supplied CPMs are not verified "
            "claims; no filter was changed."
        ),
        "exclusion_diagnostics": (
            property_diagnostics(filters) if not eligible_rows else []
        ),
    }


def exploratory_limitations(record: dict[str, Any]) -> list[str]:
    limitations = []
    if not record.get("audience_data_available"):
        limitations.append(
            "Audience demographics and segment distributions are unavailable "
            "or unverified."
        )
    if record.get("taxonomy_status") != "Verified":
        limitations.append(
            "Geography and detailed targeting taxonomy are unverified."
        )
        limitations.append("Language information is unverified.")
    if record.get("video_quality_tier") != "Premium":
        limitations.append(
            f"Premium video status is {record.get('video_quality_tier', 'Unknown')}; "
            "this is not a verified Premium classification."
        )
    if not is_planning_eligible(record):
        limitations.append(
            f"Advertising eligibility is "
            f"{record.get('advertising_eligibility', 'Unknown')}; this record "
            "is not planning-eligible."
        )
    if (
        record.get("cpm_quality_status") != "Verified"
        or record.get("cpm_gross_net_status") == "Unknown"
    ):
        limitations.append(
            "CPM source, date, and gross/net basis are not established."
        )
    if record.get("floor_cpm_quality_status") == "Estimated":
        limitations.append(
            "Floor CPM is estimated and is not a publisher-confirmed floor."
        )
    if record.get("monthly_users") is not None:
        limitations.append(
            "The supplied monthly_users count has unknown metric, geography, "
            "date, and methodology; it is not verified reach."
        )
    if record.get("audience_overlap_status") != "Independent":
        limitations.append(
            "Audience overlap or independence with other properties is "
            "unmeasured."
        )
    return limitations


def exploratory_relevance(
    record: dict[str, Any], filters: dict[str, Any]
) -> list[str]:
    labels = []
    environments = set(as_list(filters.get("environment")))
    if record.get("type") == "OTT" and (
        not environments or "OTT" in environments
    ):
        labels.append("Potential OTT candidate — audience unverified")

    media_types = set(as_list(filters.get("media_type")))
    if record.get("video_quality_tier") == "Candidate" and (
        not media_types or media_types.intersection({"Video", "Both", "Unknown"})
    ):
        labels.append("Potential video candidate — premium status unverified")

    cpm = record.get("cpm_inr")
    maximum = filters.get("cpm_max")
    minimum = filters.get("cpm_min")
    pricing_verified = (
        record.get("cpm_quality_status") == "Verified"
        and record.get("cpm_gross_net_status") != "Unknown"
    )
    pricing_note = "" if pricing_verified else " — pricing unverified"
    if maximum is not None:
        if cpm is None:
            labels.append("Insufficient evidence to assess relevance")
        elif cpm > maximum:
            labels.append(f"CPM above requested cap{pricing_note}")
        elif minimum is not None and cpm < minimum:
            labels.append(f"CPM below requested minimum{pricing_note}")
        else:
            labels.append(f"CPM within requested cap{pricing_note}")
    elif minimum is not None:
        if cpm is None:
            labels.append("Insufficient evidence to assess relevance")
        elif cpm < minimum:
            labels.append(f"CPM below requested minimum{pricing_note}")

    floor = record.get("floor_cpm_inr")
    floor_minimum = filters.get("floor_min")
    floor_maximum = filters.get("floor_max")
    if floor_minimum is not None or floor_maximum is not None:
        if floor is None:
            labels.append("Insufficient evidence to assess relevance")
        elif floor_minimum is not None and floor < floor_minimum:
            labels.append("Estimated floor CPM below requested minimum")
        elif floor_maximum is not None and floor > floor_maximum:
            labels.append("Estimated floor CPM above requested maximum")
        else:
            labels.append("Estimated floor CPM within requested range")

    if record.get("relationship_status") == "Potential overlap":
        labels.append("Potential related inventory — overlap unmeasured")

    evidence_dependent_filters = (
        "platform", "media_type", "environment", "geography", "categories",
        "languages", "affinity", "gender", "age", "income",
    )
    if any(as_list(filters.get(field)) for field in evidence_dependent_filters):
        labels.append("Insufficient evidence to assess relevance")

    if (
        as_list(filters.get("video_quality_tier"))
        and record.get("video_quality_tier")
        not in as_list(filters.get("video_quality_tier"))
    ):
        labels.append("Insufficient evidence to assess relevance")
    for field in (
        "cpm_quality_status", "advertising_eligibility", "data_confidence",
    ):
        selected = as_list(filters.get(field))
        record_value = (
            record.get("data_quality_label")
            if field == "data_confidence"
            else record.get(field)
        )
        if selected and record_value not in selected:
            labels.append("Insufficient evidence to assess relevance")

    return list(dict.fromkeys(labels)) or [
        "Insufficient evidence to assess relevance"
    ]


def exploratory_evidence(record: dict[str, Any]) -> list[dict[str, Any]]:
    provenance = record.get("field_provenance") or {}
    source_field_labels = {
        "property_name": "Property name",
        "type": "Inventory type",
        "cpm_inr": "Supplied CPM",
        "monthly_users": "Supplied monthly_users count",
    }
    known_fields = [
        label for field, label in source_field_labels.items()
        if provenance.get(field, {}).get("status") == "Provided"
    ]
    evidence = []
    if known_fields:
        evidence.append({
            "status": "Known from source",
            "fields": known_fields,
            "explanation": (
                "Copied from the supplied file; source presence does not mean "
                "independently verified."
            ),
        })

    floor_status = provenance.get("floor_cpm_inr", {}).get("status")
    if floor_status == "Estimated":
        evidence.append({
            "status": "Estimated",
            "fields": ["Floor CPM"],
            "explanation": record.get(
                "floor_cpm_methodology",
                "This is not a publisher-confirmed floor.",
            ),
        })

    unverified_fields = []
    if not record.get("audience_data_available"):
        unverified_fields.append("Audience demographics and segments")
    if record.get("taxonomy_status") != "Verified":
        unverified_fields.append("Geography, language, and targeting taxonomy")
    if record.get("video_quality_tier") != "Premium":
        unverified_fields.append("Premium video classification")
    if record.get("advertising_eligibility") not in ("Eligible", "Conditional"):
        unverified_fields.append("Advertising eligibility")
    if record.get("cpm_quality_status") != "Verified":
        unverified_fields.append("CPM pricing evidence")
    if unverified_fields:
        evidence.append({
            "status": "Unverified",
            "fields": unverified_fields,
            "explanation": (
                "The source does not establish these classifications for "
                "campaign planning."
            ),
        })

    unknown_fields = []
    if record.get("audience_metric_type") == "Unknown metric":
        unknown_fields.append("monthly_users definition")
    if record.get("audience_geography") == "Unknown":
        unknown_fields.append("Audience geography")
    if record.get("audience_as_of_date") is None:
        unknown_fields.append("Audience measurement date")
    if record.get("cpm_gross_net_status") == "Unknown":
        unknown_fields.append("CPM quote date and gross/net basis")
    if unknown_fields:
        evidence.append({
            "status": "Unknown",
            "fields": unknown_fields,
            "explanation": "No value or supporting definition was supplied.",
        })

    if record.get("relationship_status") == "Potential overlap":
        evidence.append({
            "status": "Potential overlap",
            "fields": ["Entity relationship and audience overlap"],
            "explanation": record.get(
                "relationship_reason",
                "The relationship is a candidate grouping, not a confirmed duplicate.",
            ),
        })
    return evidence


def candidate_filter_context(request: Request) -> dict[str, Any]:
    list_fields = (
        "platform", "media_type", "environment", "geography", "categories",
        "languages", "affinity", "video_quality_tier", "cpm_quality_status",
        "advertising_eligibility", "data_confidence", "gender", "age", "income",
    )
    filters = {
        field: values
        for field in list_fields
        if (values := request.query_params.getlist(field))
    }
    for field in ("cpm_min", "cpm_max", "floor_min", "floor_max"):
        raw_value = request.query_params.get(field)
        if raw_value is None:
            continue
        try:
            value = float(raw_value)
        except ValueError as error:
            raise HTTPException(
                status_code=422, detail=f"{field} must be a number."
            ) from error
        if not math.isfinite(value):
            raise HTTPException(
                status_code=422, detail=f"{field} must be finite."
            )
        filters[field] = value
    return filters


def sort_candidate_records(
    items: list[dict[str, Any]],
    sort_by: str,
    direction: str,
) -> list[dict[str, Any]]:
    descending = direction == "desc"
    fields = {
        "property_name": "property_name",
        "inventory_type": "type",
        "supplied_cpm": "cpm_inr",
        "estimated_floor_cpm": "floor_cpm_inr",
        "exploratory_relevance": "exploratory_relevance",
    }
    field = fields[sort_by]
    if sort_by in ("supplied_cpm", "estimated_floor_cpm"):
        present = [item for item in items if item.get(field) is not None]
        missing = [item for item in items if item.get(field) is None]
        present.sort(key=lambda item: item[field], reverse=descending)
        return present + missing

    def value(item: dict[str, Any]) -> str:
        raw = item.get(field, "")
        if isinstance(raw, list):
            raw = " ".join(raw)
        return str(raw).casefold()

    return sorted(items, key=value, reverse=descending)


def demo_estimated_audience(
    record: dict[str, Any], filters: dict[str, Any]
) -> int:
    audience = float(record["estimated_audience"])
    geography = as_list(filters.get("geography"))
    if "Top 8 metros" in geography:
        audience *= float(record["metro_share"])

    for field in ("gender", "age", "income"):
        selected = as_list(filters.get(field))
        if not selected:
            continue
        distribution = record[field]
        selected_values = [
            distribution.get(canonical_age(value) if field == "age" else value, 0)
            for value in selected
        ]
        audience *= sum(selected_values) / 100
    return max(0, round(audience))


def demo_matching_records(
    filters: dict[str, Any]
) -> list[dict[str, Any]]:
    rows = [
        row for row in demo_records()
        if matches_record(row, filters)
    ]
    for row in rows:
        row["demo_estimated_audience"] = demo_estimated_audience(row, filters)
    return rows


def validate_demo_filters(raw_filters: Any) -> tuple[dict[str, Any], list[str]]:
    if not isinstance(raw_filters, dict):
        raise HTTPException(
            status_code=422, detail="Demo campaign filters must be an object."
        )

    numeric_fields = {"cpm_min", "cpm_max", "floor_min", "floor_max"}
    allowed_fields = {
        "platform", "media_type", "environment", "geography", "categories",
        "languages", "affinity", "affinities", "gender", "age", "income",
        "video_quality_tier", "inventory_quality_tier", "cpm_quality_status",
        "advertising_eligibility", "data_confidence",
    } | numeric_fields
    unsupported = set(raw_filters) - allowed_fields
    if unsupported:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported demo filters: {', '.join(sorted(unsupported))}.",
        )

    numeric_filters = {}
    for field in numeric_fields.intersection(raw_filters):
        try:
            value = float(raw_filters[field])
        except (TypeError, ValueError) as error:
            raise HTTPException(
                status_code=422, detail=f"{field} must be a number."
            ) from error
        if not math.isfinite(value) or value < 0:
            raise HTTPException(
                status_code=422,
                detail=f"{field} must be a finite non-negative number.",
            )
        numeric_filters[field] = value

    categorical_filters = {
        field: value
        for field, value in raw_filters.items()
        if field not in numeric_fields
    }
    validated, warnings = validate_filters(categorical_filters, demo_options())
    if warnings:
        raise HTTPException(status_code=422, detail=warnings)
    return {**validated, **numeric_filters}, []


def demo_property_diagnostics(
    filters: dict[str, Any]
) -> list[dict[str, Any]]:
    diagnostics = []
    for row in demo_records():
        reasons = []
        for field, selected in filters.items():
            if not matches_record(row, {field: selected}):
                reasons.append(
                    f"This fictional record does not match the selected "
                    f"{field.replace('_', ' ')} value."
                )
        diagnostics.append({
            "id": row["id"],
            "property_name": row["property_name"],
            "planning_eligible": is_planning_eligible(row),
            "reasons": reasons,
        })
    return diagnostics


@app.on_event("startup")
def startup():
    if not OUT.exists():
        build()


@app.get("/", response_class=HTMLResponse)
def home():
    return (ROOT / "app" / "static" / "index.html").read_text(
        encoding="utf-8"
    )


@app.get("/api/health")
def health():
    rows = records()
    result = {
        "status": "ok",
        "records": len(rows),
        "canonical_properties": len({
            row["canonical_property_id"] for row in rows
        }),
    }
    return result


@app.get("/api/options")
def options():
    result = {
        "platform": ["Android", "iOS", "Web", "CTV/Smart TV", "Unknown"],
        "media_type": ["Display", "Video", "Both", "Unknown"],
        "environment": ["App", "OTT", "CTV", "Web", "mWeb", "Unknown"],
        "geography": ["National", "Top 8 metros", "Unknown"],
        "categories": [
            "Sports", "News", "Kids", "Entertainment", "Music",
            "Regional", "Finance", "Lifestyle", "Gaming", "Education",
            "Shopping", "Utilities", "Unknown",
        ],
        "languages": [
            "Hindi", "English", "Tamil", "Telugu", "Kannada", "Malayalam",
            "Bengali", "Marathi", "Gujarati", "Punjabi", "Odia", "Unknown",
        ],
        "affinities": [],
        "gender": ["Male", "Female", "Unknown"],
        "age": ["18-24", "25-34", "35-44", "45-54", "55+"],
        "income": [
            "Premium", "Upper-Middle", "Middle", "Lower-Middle", "Value",
        ],
        "video_quality_tier": ["Premium", "Candidate", "Unverified"],
        "cpm_quality_status": [
            "Verified", "Estimated", "Outlier", "Unverified",
        ],
        "advertising_eligibility": [
            "Eligible", "Conditional", "Restricted", "Not suitable",
            "Unverified",
        ],
        "data_confidence": [
            "High data confidence", "Medium data confidence",
            "Low data confidence", "Insufficient evidence",
        ],
    }
    result["inventory_quality_tier"] = result["video_quality_tier"]
    return result


@app.get("/api/demo/options")
def demo_options():
    result = options()
    result["affinities"] = sorted({
        affinity
        for row in demo_records()
        for affinity in row["affinities"]
    })
    return result


@app.get("/api/candidates")
def candidates(
    request: Request,
    sort_by: Literal[
        "property_name", "inventory_type", "supplied_cpm",
        "estimated_floor_cpm", "exploratory_relevance",
    ] = "property_name",
    sort_direction: Literal["asc", "desc"] = "asc",
):
    filters = candidate_filter_context(request)
    items = []
    for source_record in records():
        record = deepcopy(source_record)
        record["exploratory_candidate"] = True
        record["candidate_status"] = "Exploratory source record · Unverified"
        record["exploratory_limitations"] = exploratory_limitations(record)
        record["exploratory_relevance"] = exploratory_relevance(record, filters)
        record["exploratory_evidence"] = exploratory_evidence(record)
        items.append(record)

    items = sort_candidate_records(items, sort_by, sort_direction)
    canonical_count = len({
        item["canonical_property_id"] for item in items
    })
    return {
        "mode": "exploratory_candidate_inventory",
        "exploratory": True,
        "count": len(items),
        "source_record_count": len(items),
        "canonical_property_count": canonical_count,
        "entity_note": (
            f"{len(items)} source records represent {canonical_count} candidate "
            "entities. Some records may refer to related publishers or "
            "inventory. Audience overlap is unmeasured, so these records must "
            "not be added together as unique reach."
        ),
        "filters_used_for_relevance": filters,
        "sort_by": sort_by,
        "sort_direction": sort_direction,
        "warning": (
            "These records are exploratory only. They are not verified campaign "
            "matches or buying recommendations. Audience, taxonomy, premium "
            "status, advertising eligibility, and pricing may be unverified. "
            "Campaign filters have not been relaxed."
        ),
        "items": items,
    }


@app.get("/api/demo/inventory")
def demo_inventory(
    request: Request,
    sort_by: Literal[
        "property_name", "inventory_type", "cpm", "floor",
        "estimated_audience",
    ] = "property_name",
    sort_direction: Literal["asc", "desc"] = "asc",
):
    filters = candidate_filter_context(request)
    all_rows = demo_records()
    items = demo_matching_records(filters)
    sort_fields = {
        "property_name": "property_name",
        "inventory_type": "type",
        "cpm": "cpm_inr",
        "floor": "floor_cpm_inr",
        "estimated_audience": "demo_estimated_audience",
    }
    sort_field = sort_fields[sort_by]
    if sort_by in ("cpm", "floor", "estimated_audience"):
        present = [row for row in items if row.get(sort_field) is not None]
        missing = [row for row in items if row.get(sort_field) is None]
        present.sort(
            key=lambda row: row[sort_field],
            reverse=sort_direction == "desc",
        )
        items = present + missing
    else:
        items.sort(
            key=lambda row: str(row.get(sort_field, "")).casefold(),
            reverse=sort_direction == "desc",
        )

    eligible = [row for row in items if is_planning_eligible(row)]
    return {
        "mode": "synthetic_demo_inventory",
        "demo_mode": True,
        "demo_label": DEMO_LABEL,
        "demo_limitations": DEMO_LIMITATIONS,
        "count": len(items),
        "demo_match_count": len(items),
        "demo_record_count": len(all_rows),
        "source_record_count": len(all_rows),
        "canonical_property_count": len({
            row["canonical_property_id"] for row in all_rows
        }),
        "planning_eligible_count": len(eligible),
        "average_cpm": round(
            sum(row["cpm_inr"] for row in eligible) / len(eligible), 2
        ) if eligible else None,
        "estimated_unique_reach": None,
        "reach_type": "Unavailable",
        "overlap_warning": (
            "Unique reach is not estimated; overlap between demo audiences is "
            "unknown."
        ),
        "filters_used": filters,
        "filters": filters,
        "sort_by": sort_by,
        "sort_direction": sort_direction,
        "no_match_explanation": (
            [
                "No fictional demo records satisfy every selected constraint. "
                "The filters were not relaxed."
            ] if not items else []
        ),
        "warning": (
            "Synthetic demo data only. Assumed audience, demographic, taxonomy, "
            "pricing, quality, and eligibility values are fictional; they are "
            "not actual publisher metrics or buying recommendations."
        ),
        "items": items,
    }


@app.get("/api/inventory")
def inventory(
    platform: list[str] | None = Query(None),
    media_type: list[str] | None = Query(None),
    environment: list[str] | None = Query(None),
    geography: list[str] | None = Query(None),
    categories: list[str] | None = Query(None),
    languages: list[str] | None = Query(None),
    affinity: list[str] | None = Query(None),
    video_quality_tier: list[str] | None = Query(None),
    cpm_quality_status: list[str] | None = Query(None),
    advertising_eligibility: list[str] | None = Query(None),
    data_confidence: list[str] | None = Query(None),
    gender: list[str] | None = Query(None),
    age: list[str] | None = Query(None),
    income: list[str] | None = Query(None),
    cpm_min: float | None = None,
    cpm_max: float | None = None,
    floor_min: float | None = None,
    floor_max: float | None = None,
    sort: str = "reach",
    direction: str = "desc",
):
    filters = {
        key: value
        for key, value in {
            "platform": platform,
            "media_type": media_type,
            "environment": environment,
            "geography": geography,
            "categories": categories,
            "languages": languages,
            "affinity": affinity,
            "video_quality_tier": video_quality_tier,
            "cpm_quality_status": cpm_quality_status,
            "advertising_eligibility": advertising_eligibility,
            "data_confidence": data_confidence,
            "gender": gender,
            "age": age,
            "income": income,
            "cpm_min": cpm_min,
            "cpm_max": cpm_max,
            "floor_min": floor_min,
            "floor_max": floor_max,
        }.items()
        if value is not None
    }

    rows = filtered(filters)
    all_rows = records()

    for row in rows:
        row["filtered_reach"] = calculate_filtered_reach(
            row, geography, gender, age, income
        )
        row["top8_reach"] = None
        row["reach_share"] = None

    sort_keys = {
        "reach": "filtered_reach",
        "cpm": "cpm_inr",
        "floor": "floor_cpm_inr",
        "users": "monthly_users",
        "male": "gender.Male",
        "female": "gender.Female",
        "age_25_34": "age.25-34",
        "premium": "income.Premium",
    }

    sort_key = sort_keys.get(sort, "filtered_reach")

    def sort_value(row):
        value = row
        for part in sort_key.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        return (value is not None, value or 0)

    rows.sort(
        key=sort_value, reverse=direction.lower() != "asc"
    )

    eligible_rows = [row for row in rows if is_planning_eligible(row)]
    verified_reach_rows = [
        row for row in eligible_rows
        if row.get("audience_data_available")
        and row.get("audience_overlap_status") == "Independent"
        and row.get("filtered_reach") is not None
    ]
    combined_reach = (
        sum(row["filtered_reach"] for row in verified_reach_rows)
        if verified_reach_rows and len(verified_reach_rows) == len(eligible_rows)
        else None
    )
    return {
        "count": len(rows),
        "matching_source_records": len(rows),
        "planning_eligible_count": len(eligible_rows),
        "source_record_count": len(all_rows),
        "canonical_property_count": len({
            row["canonical_property_id"] for row in all_rows
        }),
        "average_cpm": round(
            sum(row["cpm_inr"] for row in eligible_rows) / len(eligible_rows), 2
        ) if eligible_rows else None,
        "combined_reach": combined_reach,
        "reach_type": (
            "Verified reach" if combined_reach is not None else "Unavailable"
        ),
        "overlap_warning": (
            "No reach total is shown unless audience metrics are verified and "
            "cross-property independence is documented."
        ),
        "audience_method": "Audience metric and segment distributions are unavailable.",
        "no_match_explanation": (
            no_match_explanation(filters) if not rows else []
        ),
        "zero_results": zero_results_summary(
            all_rows, rows, eligible_rows, filters
        ),
        "items": rows,
    }


@app.get("/api/inventory/{item_id}")
def detail(item_id: str):
    for row in records():
        if row["id"] == item_id:
            return row
    return {"error": "not found"}


@app.get("/api/export")
def export():
    rows = records()
    buffer = io.StringIO(newline="")
    fields = [
        "id", "source_record_id", "property_name", "source_property_name",
        "canonical_property_id", "canonical_property_name", "type",
        "relationship_status", "relationship_reason", "cpm_inr",
        "cpm_quality_status", "cpm_quality_reason", "cpm_gross_net_status",
        "floor_cpm_inr", "floor_cpm_quality_status", "monthly_users",
        "audience_metric_type", "audience_geography", "audience_source",
        "audience_as_of_date", "audience_confidence", "audience_status",
        "audience_overlap_status", "platform", "media_type", "environment",
        "geography", "categories", "languages", "affinities",
        "advertising_eligibility", "advertising_eligibility_reason",
        "video_quality_tier", "data_quality_score", "data_quality_label",
        "data_quality_score_components", "data_quality_reasons",
        "data_limitations", "field_provenance",
    ]

    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()

    for row in rows:
        item = {}
        for field in fields:
            value = row.get(field)
            item[field] = (
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, (dict, list))
                else value
            )
        writer.writerow(item)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition":
                "attachment; filename=spendoptix_inventory.csv"
        },
    )


@app.get("/api/demo/export")
def demo_export(request: Request):
    filters = candidate_filter_context(request)
    rows = demo_matching_records(filters)
    fields = [
        "demo_mode", "demo_label", "id", "property_name", "type", "platform",
        "media_type", "environment", "geography", "categories", "languages",
        "affinities", "cpm_inr", "cpm_quality_status", "cpm_methodology",
        "floor_cpm_inr", "floor_cpm_quality_status", "estimated_audience",
        "demo_estimated_audience", "metro_share", "gender", "age", "income",
        "video_quality_tier", "advertising_eligibility",
        "advertising_eligibility_reason", "audience_overlap_status",
        "demo_limitations", "field_provenance",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({
            field: (
                json.dumps(row.get(field), ensure_ascii=False)
                if isinstance(row.get(field), (dict, list))
                else row.get(field)
            )
            for field in fields
        })

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition":
                "attachment; filename=spendoptix_synthetic_demo_inventory.csv"
        },
    )


from .ai import (
    ConfiguredAIProvider,
    MockAIProvider,
    create_ai_provider,
    explain_results,
    extract_planning_context,
    validate_filters,
)

_ai_provider = create_ai_provider()


def normalize_demo_intent(brief: str, filters: dict[str, Any]) -> tuple[
    dict[str, Any], list[str]
]:
    normalized = deepcopy(filters)
    text = brief.casefold()
    asks_ott = "ott" in text or "streaming" in text
    asks_ctv = "ctv" in text or "connected tv" in text
    if asks_ott and asks_ctv and (
        "environment" in text or "inventory" in text
    ):
        normalized["environment"] = ["OTT", "CTV"]
        platforms = as_list(normalized.get("platform"))
        platforms = [
            platform for platform in platforms
            if platform != "CTV/Smart TV"
        ]
        if platforms:
            normalized["platform"] = platforms
        else:
            normalized.pop("platform", None)
        return normalized, [
            "OTT and CTV were interpreted as inventory environments, not "
            "device platforms; review this assumption before applying."
        ]
    return normalized, []


@app.post("/api/ai/parse")
def ai_parse(payload: dict[str, Any]):
    brief = str(payload.get("brief", "")).strip()

    if not brief:
        return {"error": "Campaign brief is required."}

    if len(brief) > 3000:
        return {"error": "Campaign brief must be 3000 characters or fewer."}

    target_options = demo_options() if payload.get("scope") == "demo" else options()
    provider_result = _ai_provider.interpret(brief, target_options)
    scope_assumptions = []
    if payload.get("scope") == "demo":
        provider_result["filters"], scope_assumptions = normalize_demo_intent(
            brief, provider_result["filters"]
        )
    validated, warnings = validate_filters(
        provider_result["filters"], target_options
    )

    return {
        "provider": provider_result["provider"],
        "filters": validated,
        "assumptions": provider_result["assumptions"] + scope_assumptions,
        "warnings": provider_result.get("warnings", []) + warnings,
        "planning_context": extract_planning_context(brief),
        "requires_review": True,
    }


@app.post("/api/ai/analyze")
def ai_analyze(payload: dict[str, Any]):
    filters, warnings = validate_filters(
        payload.get("filters", {}), options()
    )

    allowed_backend_fields = {
        "platform", "media_type", "environment", "geography",
        "categories", "languages", "affinity", "gender", "age",
        "income", "video_quality_tier", "inventory_quality_tier",
        "cpm_quality_status", "advertising_eligibility",
        "data_confidence", "cpm_max",
    }

    backend_filters = {
        ("affinity" if key == "affinities" else key): value
        for key, value in filters.items()
        if key in allowed_backend_fields or key == "affinities"
    }

    rows = filtered(backend_filters)

    for row in rows:
        row["filtered_reach"] = calculate_filtered_reach(
            row,
            backend_filters.get("geography"),
            backend_filters.get("gender"),
            backend_filters.get("age"),
            backend_filters.get("income"),
        )

    analysis = explain_results(filters, rows)
    all_rows = records()
    candidate_count = sum(
        row["video_quality_tier"] == "Candidate" for row in all_rows
    )
    unverified_count = sum(
        row["video_quality_tier"] == "Unverified" for row in all_rows
    )
    eligible_count = sum(is_planning_eligible(row) for row in all_rows)
    limitations = []
    if any(field in backend_filters for field in ("gender", "age", "income")):
        limitations.append(
            "Audience segment filters cannot be substantiated because no "
            "source row includes measured demographic distributions."
        )
    if backend_filters.get("video_quality_tier") == ["Premium"]:
        limitations.append(
            "No inventory is classified as verified Premium; Candidate and "
            "Unverified rows are not substituted."
        )
    if eligible_count == 0:
        limitations.append(
            "No property has verified advertising eligibility, so no record "
            "is planning-eligible."
        )

    return {
        **analysis,
        "filters": filters,
        "warnings": warnings,
        "reach_type": "Unavailable",
        "audience_method": "No verified audience metric is available.",
        "evidence_summary": {
            "source_records": len(all_rows),
            "canonical_properties": len({
                row["canonical_property_id"] for row in all_rows
            }),
            "planning_eligible": eligible_count,
            "candidate_inventory": candidate_count,
            "unverified_inventory": unverified_count,
            "verified_premium_inventory": sum(
                row["video_quality_tier"] == "Premium" for row in all_rows
            ),
        },
        "limitations": limitations,
        "property_diagnostics": property_diagnostics(backend_filters),
    }


@app.post("/api/demo/analyze")
def demo_analyze(payload: dict[str, Any]):
    filters, warnings = validate_demo_filters(payload.get("filters", {}))
    rows = demo_matching_records(filters)
    eligible = [row for row in rows if is_planning_eligible(row)]
    return {
        "mode": "synthetic_demo_analysis",
        "demo_mode": True,
        "demo_label": DEMO_LABEL,
        "match_count": len(rows),
        "planning_eligible_count": len(eligible),
        "matching_properties": [row["property_name"] for row in rows],
        "insight": (
            f"{len(rows)} fictional demo records match the selected filters; "
            f"{len(eligible)} satisfy the demo-only planning assumptions. "
            "These results are not actual inventory recommendations."
        ),
        "filters": filters,
        "warnings": warnings,
        "reach_type": "Unavailable",
        "audience_method": (
            "Synthetic per-record assumptions only; unique reach is not estimated."
        ),
        "limitations": DEMO_LIMITATIONS,
        "property_diagnostics": (
            demo_property_diagnostics(filters) if not rows else []
        ),
    }


@app.get("/api/ai/status")
def ai_status():
    selected = type(_ai_provider).__name__
    is_gemini = selected == "ConfiguredAIProvider"
    return {
        "provider": "gemini" if is_gemini else "mock",
        "provider_configured": (
            bool(getattr(_ai_provider, "api_key", ""))
            if is_gemini else True
        ),
        "model": getattr(_ai_provider, "model", None),
        "last_error_type": getattr(_ai_provider, "last_error", None),
        "last_http_status": getattr(_ai_provider, "last_http_status", None),
    }


@app.post("/api/ai/plan")
def ai_plan(payload: dict[str, Any]):
    """Build a transparent, equal-allocation campaign scenario."""
    try:
        budget = float(payload.get("budget_inr", 0))
    except (TypeError, ValueError):
        return {"error": "Enter a valid campaign budget."}

    if not 0 < budget <= 1_000_000_000:
        return {"error": "Budget must be greater than zero and at most ₹100 crore."}
    budget = round(budget, 2)

    filters, warnings = validate_filters(
        payload.get("filters", {}), options()
    )

    allowed_backend_fields = {
        "platform", "media_type", "environment", "geography",
        "categories", "languages", "affinity", "gender", "age",
        "income", "video_quality_tier", "inventory_quality_tier",
        "cpm_quality_status", "advertising_eligibility",
        "data_confidence", "cpm_max",
    }

    backend_filters = {
        ("affinity" if key == "affinities" else key): value
        for key, value in filters.items()
        if key in allowed_backend_fields or key == "affinities"
    }

    matching_rows = filtered(backend_filters)
    rows = [
        row for row in matching_rows
        if is_planning_eligible(row)
    ]

    if not rows:
        return {
            "budget_inr": budget,
            "match_count": 0,
            "matching_source_records": len(matching_rows),
            "allocations": [],
            "total_allocated_inr": 0.0,
            "total_estimated_impressions": 0,
            "gross_eligible_audience": None,
            "reach_note": (
                "No matching record has both verified/conditional advertising "
                "eligibility and a supported CPM. Unverified records were not "
                "used for planning."
            ),
            "filters": filters,
            "warnings": warnings,
            "property_diagnostics": property_diagnostics(backend_filters),
        }

    # Split integer cents so the allocations reconcile exactly to the budget.
    budget_cents = round(budget * 100)
    base_cents, remainder_cents = divmod(budget_cents, len(rows))
    allocations = []

    for index, row in enumerate(rows):
        cpm = float(row.get("cpm_inr") or 0)
        if cpm <= 0:
            continue

        allocation = (
            base_cents + (1 if index < remainder_cents else 0)
        ) / 100
        eligible_reach = calculate_filtered_reach(
            row,
            backend_filters.get("geography"),
            backend_filters.get("gender"),
            backend_filters.get("age"),
            backend_filters.get("income"),
        )

        estimated_impressions = allocation / cpm * 1000

        allocations.append({
            "property_name": row["property_name"],
            "cpm_inr": round(cpm, 2),
            "budget_allocation_inr": allocation,
            "estimated_impressions": round(estimated_impressions),
            "gross_eligible_audience": (
                round(eligible_reach) if eligible_reach is not None else None
            ),
        })

    if not allocations:
        return {
            "error": "Matching inventory has no usable CPM values.",
            "filters": filters,
            "warnings": warnings,
        }


    total_impressions = sum(
        item["estimated_impressions"] for item in allocations
    )
    reach_values = [
        item["gross_eligible_audience"] for item in allocations
    ]
    gross_audience = (
        sum(reach_values)
        if all(value is not None for value in reach_values)
        and all(row.get("audience_overlap_status") == "Independent" for row in rows)
        else None
    )

    return {
        "budget_inr": round(budget, 2),
        "match_count": len(allocations),
        "matching_source_records": len(matching_rows),
        "allocation_method": "Equal budget allocation across matching properties.",
        "allocations": allocations,
        "total_allocated_inr": round(
            sum(item["budget_allocation_inr"] for item in allocations), 2
        ),
        "total_estimated_impressions": total_impressions,
        "gross_eligible_audience": gross_audience,
        "reach_note": (
            "Audience reach is unavailable unless metrics are verified and "
            "cross-property independence is documented."
        ),
        "impressions_note": (
            "Impressions are estimated as allocated budget divided by rate-card "
            "CPM, multiplied by 1,000. Actual delivery may differ."
        ),
        "filters": filters,
        "warnings": warnings,
    }
@app.post("/api/demo/plan")
def demo_plan(payload: dict[str, Any]):
    try:
        budget = float(payload.get("budget_inr", 0))
    except (TypeError, ValueError):
        return {"error": "Enter a valid campaign budget."}
    if not math.isfinite(budget) or not 0 < budget <= 1_000_000_000:
        return {
            "error": "Budget must be greater than zero and at most ₹100 crore."
        }
    budget = round(budget, 2)

    filters, warnings = validate_demo_filters(payload.get("filters", {}))
    matching_rows = demo_matching_records(filters)
    rows = [
        row for row in matching_rows
        if is_planning_eligible(row)
    ]
    if not rows:
        return {
            "mode": "synthetic_demo_plan",
            "demo_mode": True,
            "demo_label": DEMO_LABEL,
            "budget_inr": budget,
            "total_budget_inr": budget,
            "match_count": 0,
            "matching_source_records": len(matching_rows),
            "planning_eligible_count": 0,
            "allocations": [],
            "total_allocated_inr": 0.0,
            "total_estimated_impressions": 0,
            "estimated_unique_reach": None,
            "gross_eligible_audience": None,
            "reach_note": (
                "No fictional demo record matches every selected constraint "
                "and the demo-only planning assumptions. Your filters were not "
                "relaxed and the budget was not allocated."
            ),
            "filters": filters,
            "warnings": warnings,
            "property_diagnostics": demo_property_diagnostics(filters),
        }

    budget_cents = round(budget * 100)
    base_cents, remainder_cents = divmod(budget_cents, len(rows))
    allocations = []
    for index, row in enumerate(rows):
        allocation = (
            base_cents + (1 if index < remainder_cents else 0)
        ) / 100
        cpm = float(row["cpm_inr"])
        allocations.append({
            "property_name": row["property_name"],
            "cpm_inr": round(cpm, 2),
            "cpm_status": "Synthetic assumption",
            "budget_allocation_inr": allocation,
            "estimated_impressions": round(allocation / cpm * 1000),
            "demo_estimated_audience": row["demo_estimated_audience"],
            "audience_status": "Synthetic assumption",
        })

    return {
        "mode": "synthetic_demo_plan",
        "demo_mode": True,
        "demo_label": DEMO_LABEL,
        "budget_inr": budget,
        "total_budget_inr": budget,
        "match_count": len(allocations),
        "matching_source_records": len(matching_rows),
        "planning_eligible_count": len(rows),
        "allocation_method": (
            "Equal budget allocation across matching synthetic demo records."
        ),
        "allocations": allocations,
        "total_allocated_inr": round(
            sum(item["budget_allocation_inr"] for item in allocations), 2
        ),
        "total_estimated_impressions": sum(
            item["estimated_impressions"] for item in allocations
        ),
        "estimated_unique_reach": None,
        "gross_eligible_audience": None,
        "reach_note": (
            "Unique reach is unavailable because audience overlap is unmeasured; "
            "all audience and impression values are synthetic assumptions."
        ),
        "impressions_note": (
            "Illustrative impressions equal allocated budget divided by the "
            "synthetic CPM assumption, multiplied by 1,000. Actual delivery "
            "cannot be inferred."
        ),
        "filters": filters,
        "warnings": warnings,
    }
