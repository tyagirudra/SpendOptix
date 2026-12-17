from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/inventory.csv"
OUT = ROOT / "data/processed/inventory.json"

SOURCE = "data/raw/inventory.csv"
UNKNOWN = "Unknown"


def key(name: str) -> str:
    value = re.sub(r"[^a-z0-9 ]", " ", str(name).lower())
    value = re.sub(
        r"\b(movies|tv shows|series|live tv|watch|find|browsehere|stream|and|the|app)\b",
        " ",
        value,
    )
    return re.sub(r"\s+", " ", value).strip()


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def canonical_entity(name: str) -> tuple[str, str]:
    compact = re.sub(r"[^a-z0-9]", "", name.lower())
    if "jiohotstar" in compact:
        return "jiohotstar", "JioHotstar"
    if "zee5" in compact:
        return "zee5", "ZEE5"
    if "jiotv" in compact:
        return "jiotv-plus", "JioTV+"
    if "aajtak" in compact:
        return "aajtak", "Aaj Tak"
    return f"property-{slug(name)}", name


def floor_factor_for(name: str, typ: str) -> float:
    """Retain the original indicative floor-factor model, clearly labelled below."""
    lowered = name.lower()
    if "jiohotstar" in lowered:
        return 0.68
    if "zee5" in lowered:
        return 0.65
    if "aaj tak" in lowered or "aajtak" in lowered:
        return 0.72
    if "sun nxt" in lowered:
        return 0.65
    if "moneycontrol" in lowered:
        return 0.70
    if "cricbuzz" in lowered:
        return 0.68
    if "learncbse" in lowered:
        return 0.70
    if any(term in lowered for term in ("drama", "reels", "viki")):
        return 0.62
    if typ == "CTV":
        return 0.65
    return 0.70


def video_quality_for(name: str, typ: str) -> dict[str, Any]:
    lowered = name.lower()

    if "jiohotstar" in lowered:
        if typ == "CTV":
            method = (
                "Existing project evidence describes premium content "
                "placements and dedicated CTV advertising formats. This "
                "supports candidate placement availability, not blanket "
                "premium status for every impression."
            )
            evidence = [
                {
                    "title": "JioHotstar CTV Playbook",
                    "url": "https://ads.jiostar.com/jiohotstarctvplaybook/",
                    "supports": (
                        "Candidate evidence for premium content placements "
                        "and CTV formats; placement-level eligibility remains "
                        "unconfirmed."
                    ),
                }
            ]
        else:
            method = (
                "Existing project evidence describes video ad formats, but "
                "does not establish that all OTT placements are premium."
            )
            evidence = [
                {
                    "title": "JioHotstar official ad formats",
                    "url": "https://ads.hotstar.com/ad-formats",
                    "supports": (
                        "Candidate evidence for video advertising formats; "
                        "premium placement status remains unconfirmed."
                    ),
                },
                {
                    "title": "JioHotstar CTV Playbook",
                    "url": "https://ads.jiostar.com/jiohotstarctvplaybook/",
                    "supports": (
                        "CTV-specific candidate evidence; not generalized to "
                        "OTT inventory."
                    ),
                },
            ]
        return {
            "tier": "Candidate",
            "status": "Candidate; not independently revalidated in this pass",
            "method": method,
            "confidence": "Low",
            "evidence": evidence,
        }

    if typ == "CTV" and "samsung" in lowered:
        return {
            "tier": "Candidate",
            "status": "Candidate; not independently revalidated in this pass",
            "method": (
                "Existing project reference describes a Samsung TV Plus "
                "India advertising partnership; the supplied inventory "
                "placement still requires confirmation."
            ),
            "confidence": "Low",
            "evidence": [
                {
                    "title": "Magnite Samsung TV Plus India partnership",
                    "url": (
                        "https://www.magnite.com/press/"
                        "magnite-expands-ctv-business-in-india-with-samsung-ads/"
                    ),
                    "supports": (
                        "Candidate evidence for programmatic OTT/CTV "
                        "availability in India."
                    ),
                }
            ],
        }

    if "plex" in lowered:
        return {
            "tier": "Candidate",
            "status": "Candidate; India availability not established",
            "method": (
                "Existing project reference describes global video products; "
                "India-specific availability for this supplied row is not "
                "established."
            ),
            "confidence": "Low",
            "evidence": [
                {
                    "title": "Plex advertising solutions",
                    "url": "https://www.plex.tv/advertising/solutions/",
                    "supports": (
                        "Candidate evidence for global video advertising "
                        "products; not India-specific."
                    ),
                }
            ],
        }

    if "viki" in lowered:
        return {
            "tier": "Candidate",
            "status": "Candidate; placement and India availability unconfirmed",
            "method": (
                "Existing project reference describes global advertising "
                "opportunities; specific formats and India availability "
                "remain unconfirmed."
            ),
            "confidence": "Low",
            "evidence": [
                {
                    "title": "Rakuten Viki advertising",
                    "url": "https://www.viki.com/advertise",
                    "supports": (
                        "Candidate evidence for global advertising "
                        "opportunities; not India-specific."
                    ),
                }
            ],
        }

    return {
        "tier": "Unverified",
        "status": "Unverified",
        "method": (
            "No property-specific evidence is attached to this source row. "
            "The supplied inventory type alone does not establish video or "
            "premium placement availability."
        ),
        "confidence": "Low",
        "evidence": [],
    }


def _field_provenance(
    status: str,
    method: str,
    confidence: str,
    limitations: str,
) -> dict[str, str]:
    return {
        "status": status,
        "method": method,
        "confidence": confidence,
        "source": SOURCE,
        "limitations": limitations,
    }


def _quality_score() -> tuple[int, str, dict[str, dict[str, Any]]]:
    components = {
        "audience_metric_reliability": {
            "score": 0,
            "max": 20,
            "reason": "The monthly_users metric is undefined.",
        },
        "audience_source_quality": {
            "score": 0,
            "max": 15,
            "reason": "No publisher or measurement source is supplied.",
        },
        "geographic_relevance": {
            "score": 0,
            "max": 10,
            "reason": "Audience geography is not supplied.",
        },
        "taxonomy_confidence": {
            "score": 0,
            "max": 15,
            "reason": "Detailed platform, media, content, and language evidence is absent.",
        },
        "pricing_confidence": {
            "score": 2,
            "max": 15,
            "reason": "A CPM value is supplied, but its source and commercial basis are unknown.",
        },
        "advertising_eligibility": {
            "score": 0,
            "max": 10,
            "reason": "Ad availability and suitability are not documented.",
        },
        "data_freshness": {
            "score": 0,
            "max": 5,
            "reason": "No source date or last-verified date is supplied.",
        },
        "entity_overlap_risk": {
            "score": 0,
            "max": 10,
            "reason": "Audience overlap has not been measured.",
        },
    }
    score = sum(component["score"] for component in components.values())
    label = (
        "High data confidence" if score >= 80 else
        "Medium data confidence" if score >= 60 else
        "Low data confidence" if score >= 35 else
        "Insufficient evidence"
    )
    return score, label, components


def build() -> list[dict[str, Any]]:
    with RAW.open(newline="", encoding="utf-8-sig") as source_file:
        source_rows = list(csv.DictReader(source_file))

    records: list[dict[str, Any]] = []
    identities = [canonical_entity(row["property_name"]) for row in source_rows]
    entity_counts = Counter(entity_id for entity_id, _ in identities)
    price_counts = Counter(
        float(row["cpm_inr"]) for row in source_rows if row.get("cpm_inr")
    )
    base_ids = Counter(
        f"{slug(row['property_name'])}-{slug(row['type'])}"
        for row in source_rows
    )
    seen_base_ids: Counter[str] = Counter()

    for index, row in enumerate(source_rows, start=1):
        source_name = row["property_name"].strip()
        typ = row["type"].strip()
        canonical_id, canonical_name = identities[index - 1]
        base_id = f"{slug(source_name)}-{slug(typ)}"
        seen_base_ids[base_id] += 1
        record_id = (
            f"{base_id}-source-{index:03d}"
            if base_ids[base_id] > 1
            else base_id
        )
        try:
            monthly_users = int(row["monthly_users"].replace(",", ""))
        except (AttributeError, TypeError, ValueError):
            monthly_users = None
        try:
            cpm = float(row["cpm_inr"])
        except (TypeError, ValueError):
            cpm = None

        relationship_status = (
            "Potential overlap" if entity_counts[canonical_id] > 1 else "Unknown"
        )
        relationship_reason = (
            "Rows share a candidate canonical brand grouping. This is not "
            "proof of duplicate inventory; audience overlap is unmeasured."
            if relationship_status == "Potential overlap"
            else "No relationship or independence evidence is supplied."
        )
        quality = video_quality_for(source_name, typ)
        floor = (
            round(cpm * floor_factor_for(source_name, typ), 2)
            if cpm is not None
            else None
        )
        price_frequency = price_counts.get(cpm, 0) if cpm is not None else 0
        price_flags = []
        if price_frequency > 1:
            price_flags.append(
                f"Exact CPM value appears in {price_frequency} source records."
            )
        if price_frequency >= 5:
            pricing_status = "Outlier"
            price_flags.append(
                "Repeated cluster is unusually large in this 30-row sample; "
                "verify the source before commercial use."
            )
        else:
            pricing_status = "Unverified"
        if not price_flags:
            price_flags.append(
                "No pricing source, quote date, or gross/net basis is provided."
            )

        score, score_label, components = _quality_score()
        limitations = [
            "monthly_users is preserved exactly as a supplied count, but its "
            "metric, geography, date, and source are unknown.",
            "Do not interpret the supplied count as India MAU or verified reach.",
            "Audience overlap between properties and environments is unknown.",
            "Detailed taxonomy values are Unknown until supported by evidence.",
        ]
        record: dict[str, Any] = {
            "data_model_version": 2,
            "id": record_id,
            "source_record_id": f"source-{index:03d}",
            "property_name": source_name,
            "source_property_name": source_name,
            "type": typ,
            "brand_key": canonical_id,
            "canonical_property_id": canonical_id,
            "canonical_property_name": canonical_name,
            "parent_entity": None,
            "relationship_status": relationship_status,
            "relationship_reason": relationship_reason,
            "cpm_inr": cpm,
            "cpm_quality_status": pricing_status,
            "cpm_quality_reason": " ".join(price_flags),
            "cpm_quality_flags": price_flags,
            "cpm_gross_net_status": "Unknown",
            "cpm_methodology": (
                "Copied from the supplied cpm_inr column. The source, date, "
                "currency basis, gross/net basis, and quote status are unknown."
            ),
            "floor_cpm_inr": floor,
            "floor_cpm_quality_status": "Estimated",
            "floor_cpm_methodology": (
                "Legacy indicative factor applied to supplied CPM; this is "
                "not a publisher floor or clearing price."
            ),
            "monthly_users": monthly_users,
            "reported_monthly_users": monthly_users,
            "audience_metric_type": "Unknown metric",
            "audience_geography": "Unknown",
            "audience_source": "Not identified in supplied CSV",
            "audience_as_of_date": None,
            "audience_confidence": "Unknown",
            "audience_status": "Unverified",
            "audience_methodology": (
                "Value copied from monthly_users without interpreting the "
                "underlying metric."
            ),
            "audience_limitation": (
                "Could represent users, reach, downloads, visits, or another "
                "metric. Geography and date are unknown; not planning reach."
            ),
            "audience_overlap_status": relationship_status,
            "audience_data_available": False,
            "gender": None,
            "age": None,
            "income": None,
            "metro_share": None,
            "platform": ["Unknown"],
            "media_type": ["Unknown"],
            "environment": [typ if typ in {"OTT", "CTV", "Web"} else UNKNOWN],
            "geography": ["Unknown"],
            "categories": ["Unknown"],
            "languages": ["Unknown"],
            "affinities": [],
            "taxonomy_status": "Unverified",
            "taxonomy_limitation": (
                "The source CSV contains no platform, media format, content, "
                "language, or audience targeting evidence."
            ),
            "video_quality_tier": quality["tier"],
            "inventory_quality_tier": quality["tier"],
            "video_quality": quality,
            "advertising_eligibility": "Unverified",
            "advertising_eligibility_reason": (
                "No property-specific ad availability, restriction, or "
                "suitability evidence is present in the supplied data."
            ),
            "planning_eligible": False,
            "last_verified_date": None,
            "data_limitations": limitations,
            "data_quality_score": score,
            "data_quality_label": score_label,
            "data_quality_score_components": components,
            "data_quality_reasons": [
                component["reason"] for component in components.values()
                if component["score"] < component["max"]
            ],
        }

        unknown_field = _field_provenance(
            "Unverified",
            "No supporting property-level evidence is included in the CSV.",
            "Low",
            "Value remains Unknown; do not treat as a verified classification.",
        )
        provenance = {
            "data_model_version": _field_provenance(
                "Derived",
                "Version marker used to detect stale processed inventory files.",
                "High",
                "Not a publisher data field.",
            ),
            "id": _field_provenance(
                "Derived",
                "Generated from the source name and supplied inventory type.",
                "High",
                "Internal row identifier, not a publisher identifier.",
            ),
            "source_record_id": _field_provenance(
                "Derived",
                "One-based row number in the supplied source CSV.",
                "High",
                "Stable only while source row order remains unchanged.",
            ),
            "brand_key": _field_provenance(
                "Derived",
                "Aliases the candidate canonical_property_id.",
                "Low",
                "Candidate entity grouping is name-token-based and unverified.",
            ),
            "property_name": _field_provenance(
                "Provided",
                "Copied from the property_name CSV column.",
                "High",
                "Faithful copy does not establish publisher ownership.",
            ),
            "source_property_name": _field_provenance(
                "Provided",
                "Copied verbatim from the source property_name column.",
                "High",
                "Source naming has not been independently audited.",
            ),
            "type": _field_provenance(
                "Provided",
                "Copied from the source type column.",
                "High",
                "Source inventory-type labels have not been independently verified.",
            ),
            "canonical_property_id": _field_provenance(
                "Derived",
                "Candidate entity grouping based on normalized source-name tokens.",
                "Low",
                "Potential overlap is not proof of duplicate inventory or common ownership.",
            ),
            "canonical_property_name": _field_provenance(
                "Derived",
                "Human-readable label assigned to the candidate entity grouping.",
                "Low",
                "Requires publisher or supply-path confirmation.",
            ),
            "relationship_status": _field_provenance(
                relationship_status,
                relationship_reason,
                "Low",
                "No audience deduplication is performed from this relationship alone.",
            ),
            "cpm_inr": _field_provenance(
                "Provided",
                "Copied from the cpm_inr CSV column.",
                "Unknown",
                "Source, date, commercial basis, and gross/net status are absent.",
            ),
            "cpm_quality_status": _field_provenance(
                pricing_status,
                "Repeated exact source values are flagged by frequency; no market benchmark is assumed.",
                "Low",
                "A flagged cluster requires source verification; values are not altered.",
            ),
            "cpm_gross_net_status": unknown_field,
            "floor_cpm_inr": _field_provenance(
                "Estimated",
                "Legacy indicative factor applied to the supplied CPM.",
                "Low",
                "Not a publisher-confirmed floor or clearing price.",
            ),
            "monthly_users": _field_provenance(
                "Provided",
                "Copied from monthly_users; the metric is intentionally not inferred.",
                "Unknown",
                "Do not treat as India MAU, unique users, or verified reach.",
            ),
            "audience_metric_type": unknown_field,
            "audience_geography": unknown_field,
            "audience_source": unknown_field,
            "audience_as_of_date": unknown_field,
            "audience_confidence": unknown_field,
            "audience_methodology": _field_provenance(
                "Derived",
                record["audience_methodology"],
                "High",
                record["audience_limitation"],
            ),
            "audience_overlap_status": _field_provenance(
                relationship_status,
                relationship_reason,
                "Low",
                "Related records must not be added as unique reach.",
            ),
            "platform": unknown_field,
            "media_type": unknown_field,
            "environment": _field_provenance(
                "Provided",
                "Copied from the source type column as an environment label.",
                "Low",
                "The source type has not been independently verified.",
            ),
            "geography": unknown_field,
            "categories": unknown_field,
            "languages": unknown_field,
            "affinities": unknown_field,
            "gender": unknown_field,
            "age": unknown_field,
            "income": unknown_field,
            "metro_share": unknown_field,
            "video_quality_tier": _field_provenance(
                quality["status"],
                quality["method"],
                quality["confidence"],
                "Candidate is not verified Premium; see attached evidence references.",
            ),
            "advertising_eligibility": _field_provenance(
                "Unverified",
                record["advertising_eligibility_reason"],
                "Low",
                "Not eligible for confirmed planning until evidence is supplied.",
            ),
            "data_quality_score": _field_provenance(
                "Derived",
                "Transparent weighted evidence score; see component breakdown.",
                "High",
                "A low score means evidence is insufficient, not that the property is bad.",
            ),
            "last_verified_date": unknown_field,
        }
        provenance.update({
            "parent_entity": unknown_field,
            "relationship_reason": provenance["relationship_status"],
            "cpm_quality_reason": provenance["cpm_quality_status"],
            "cpm_quality_flags": provenance["cpm_quality_status"],
            "cpm_methodology": provenance["cpm_inr"],
            "floor_cpm_quality_status": provenance["floor_cpm_inr"],
            "floor_cpm_methodology": provenance["floor_cpm_inr"],
            "reported_monthly_users": provenance["monthly_users"],
            "audience_status": provenance["audience_metric_type"],
            "audience_limitation": provenance["audience_metric_type"],
            "audience_data_available": provenance["audience_metric_type"],
            "taxonomy_status": provenance["platform"],
            "taxonomy_limitation": provenance["platform"],
            "video_quality": provenance["video_quality_tier"],
            "inventory_quality_tier": provenance["video_quality_tier"],
            "advertising_eligibility_reason": provenance["advertising_eligibility"],
            "planning_eligible": _field_provenance(
                "Derived",
                "True only when advertising eligibility and commercial pricing are supported.",
                "High",
                "False for every current source row; neither requirement has evidence.",
            ),
            "data_quality_label": provenance["data_quality_score"],
            "data_quality_score_components": provenance["data_quality_score"],
            "data_quality_reasons": provenance["data_quality_score"],
            "data_limitations": provenance["audience_metric_type"],
        })
        record["field_provenance"] = provenance
        record["provenance"] = {
            "audience": provenance["audience_metric_type"],
            "platform": provenance["platform"],
            "metro_share": provenance["metro_share"],
            "floor_cpm": provenance["floor_cpm_inr"],
        }
        records.append(record)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return records


if __name__ == "__main__":
    rows = build()
    canonical_count = len({row["canonical_property_id"] for row in rows})
    print(
        f"Built {len(rows)} source rows across {canonical_count} "
        f"candidate canonical entities -> {OUT}"
    )
