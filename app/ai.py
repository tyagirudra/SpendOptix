from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol
import re

from dotenv import load_dotenv


class AIProvider(Protocol):
    def interpret(self, brief: str, options: dict[str, list[str]]) -> dict[str, Any]:
        ...


class MockAIProvider:
    """Deterministic provider used until a real LLM is configured."""

    def interpret(self, brief: str, options: dict[str, list[str]]) -> dict[str, Any]:
        text = brief.lower()
        filters: dict[str, Any] = {}
        assumptions: list[str] = []

        def choose(field: str, aliases: dict[str, list[str]]) -> list[str]:
            available = options.get(field, [])
            found = []
            for canonical, terms in aliases.items():
                if field == "gender":
                    matched = any(
                        re.search(r"\b" + re.escape(term) + r"\b", text)
                        for term in terms
                    )
                else:
                    matched = any(term in text for term in terms)

                if canonical in available and matched:
                    found.append(canonical)
            return found

        aliases = {
            "platform": {
                "Android": ["android"],
                "iOS": ["ios", "iphone"],
                "Web": ["web"],
                "CTV/Smart TV": ["ctv", "connected tv", "smart tv"],
            },
            "media_type": {
                "Video": ["video", "ott", "premium video", "pre-roll", "mid-roll"],
                "Display": ["display", "banner"],
            },
            "environment": {
                "OTT": ["ott", "streaming"],
                "CTV": ["ctv", "connected tv", "smart tv"],
                "App": ["app", "in-app"],
                "Web/mWeb": ["website", "web inventory", "web/mweb"],
            },
            "geography": {
                "Top 8 metros": ["metro", "metros", "urban", "top 8"],
                "National": ["national", "pan india", "all india"],
            },
            "categories": {
                "Sports": ["sports", "cricket"],
                "News": ["news"],
                "Kids": ["kids", "children"],
                "Entertainment": ["entertainment"],
                "Music": ["music"],
                "Regional": ["regional"],
                "Finance": ["finance", "financial"],
                "Lifestyle": ["lifestyle"],
                "Gaming": ["gaming", "games"],
                "Education": ["education"],
                "Shopping": ["shopping"],
                "Utilities": ["utilities"],
            },
            "languages": {
                language: [language.lower()]
                for language in options.get("languages", [])
            },
            "affinities": {
                affinity: [affinity.lower()]
                for affinity in options.get("affinities", [])
            },
            "gender": {
                "Female": ["women", "woman", "female"],
                "Male": ["men", "man", "male"],
                "Unknown": ["unknown gender"],
            },
            "age": {
                "18-24": ["18-24", "18 to 24", "18–24"],
                "25-34": ["25-34", "25 to 34", "25–34"],
                "35-44": ["35-44", "35 to 44", "35–44"],
                "45-54": ["45-54", "45 to 54", "45–54"],
                "55+": ["55+", "55 plus", "over 55"],
            },
            "income": {
                "Premium": ["premium income", "high income"],
                "Upper-Middle": ["upper-middle"],
                "Middle": ["middle income"],
                "Lower-Middle": ["lower-middle"],
                "Value": ["value income", "low income"],
            },
            "video_quality_tier": {
                "Premium": ["premium video", "premium inventory"],
                "Candidate": ["candidate inventory"],
                "Unverified": ["unverified inventory"],
            },
        }

        for field, mapping in aliases.items():
            selected = choose(field, mapping)
            if selected:
                filters[field] = selected

        # Explicitly interpret "premium video" as a quality constraint,
        # not merely a generic video format.
        if "premium video" in text:
            filters["media_type"] = ["Video"]
            filters["video_quality_tier"] = ["Premium"]

        # Rate-card CPM maximum
        match = re.search(
            r"(?:under|below|less than|maximum|max(?:imum)?(?: cpm)?|up to)"
            r"\s*₹?\s*([0-9,]+)",
            text,
        )
        if match:
            filters["cpm_max"] = float(match.group(1).replace(",", ""))

        if "cpm" in text and "cpm_max" not in filters:
            match = re.search(r"₹\s*([0-9,]+)", text)
            if match:
                filters["cpm_max"] = float(match.group(1).replace(",", ""))

        if "premium video" in text:
            assumptions.append(
                "Premium video is interpreted as Video media type plus Premium quality tier."
            )

        if "metro" in text or "urban" in text:
            assumptions.append(
                "Metro targeting uses the Top 8 metros inventory geography."
            )

        if not filters:
            assumptions.append(
                "No supported constraints were confidently identified. Review the brief or add more explicit targeting terms."
            )

        return {
            "filters": filters,
            "assumptions": assumptions,
            "provider": "mock",
        }


def validate_filters(
    filters: dict[str, Any],
    options: dict[str, list[str]],
) -> tuple[dict[str, Any], list[str]]:
    allowed = {
        "platform", "media_type", "environment", "geography",
        "categories", "languages", "affinities", "gender",
        "age", "income", "video_quality_tier", "inventory_quality_tier",
        "cpm_quality_status", "advertising_eligibility", "data_confidence",
    }

    validated: dict[str, Any] = {}
    warnings: list[str] = []

    for field, value in filters.items():
        if field == "cpm_max":
            try:
                number = float(value)
                if number < 0:
                    raise ValueError
                validated[field] = number
            except (TypeError, ValueError):
                warnings.append("Invalid maximum CPM was ignored.")
            continue

        if field not in allowed:
            warnings.append(f"Unsupported filter '{field}' was ignored.")
            continue

        values = value if isinstance(value, list) else [value]
        option_field = (
            "video_quality_tier"
            if field == "inventory_quality_tier"
            else field
        )
        valid_values = options.get(option_field, [])

        # Premium is a valid targeting requirement even when no current
        # inventory record is classified as Premium.
        if option_field == "video_quality_tier":
            valid_values = list(dict.fromkeys([*valid_values, "Premium"]))

        accepted = [v for v in values if v in valid_values]

        if len(accepted) != len(values):
            warnings.append(f"Some unsupported values for '{field}' were ignored.")

        if accepted:
            validated[field] = accepted

    return validated, warnings


def explain_results(
    filters: dict[str, Any],
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    if not items:
        suggestions = []

        for field in (
            "video_quality_tier",
            "affinities",
            "categories",
            "languages",
            "geography",
            "gender",
            "age",
            "income",
        ):
            if field in filters:
                suggestion = dict(filters)
                suggestion.pop(field)
                suggestions.append({
                    "remove_filter": field,
                    "description": f"Review relaxing the {field.replace('_', ' ')} constraint.",
                    "proposed_filters": suggestion,
                })

        return {
            "match_count": 0,
            "insight": (
                "No properties satisfy all selected constraints. "
                "The current requirements have been preserved; no filter was "
                "relaxed automatically."
            ),
            "suggestions": suggestions[:4],
        }

    names = [item["property_name"] for item in items]
    eligible = [
        item for item in items
        if item.get("planning_eligible")
        and item.get("advertising_eligibility") in ("Eligible", "Conditional")
        and item.get("cpm_quality_status") in ("Verified", "Estimated")
    ]

    return {
        "match_count": len(items),
        "insight": (
            f"{len(items)} source records match the filter values; "
            f"{len(eligible)} are currently planning-eligible. "
            + (
                f"Eligible records have an average CPM of ₹{sum(float(item['cpm_inr']) for item in eligible) / len(eligible):,.2f}."
                if eligible else
                "No eligible average CPM or verified reach is available."
            )
        ),
        "matching_properties": names,
        "suggestions": [],
    }


class ConfiguredAIProvider:
    """Uses Gemini when configured; otherwise safely falls back to MockAIProvider."""

    def __init__(self):
        import os
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self.mock = MockAIProvider()
        self.last_error = None
        self.last_http_status = None

    def interpret(self, brief: str, options: dict[str, list[str]]) -> dict[str, Any]:
        if not self.api_key:
            return self.mock.interpret(brief, options)

        try:
            return self._interpret_with_gemini(brief, options)
        except Exception as exc:
            self.last_error = type(exc).__name__
            self.last_http_status = getattr(exc, "code", None)

            result = self.mock.interpret(brief, options)
            result["provider"] = "mock-fallback"
            result["assumptions"].append(
                "Gemini request failed. A deterministic fallback interpreted this brief."
            )
            result["warnings"] = [
                "Gemini request failed. Diagnostic type: "
                + self.last_error
                + (
                    f"; HTTP status: {self.last_http_status}"
                    if self.last_http_status is not None else ""
                )
            ]
            return result

    def _interpret_with_gemini(
        self, brief: str, options: dict[str, list[str]]
    ) -> dict[str, Any]:
        import json
        import urllib.request
        import urllib.parse

        allowed_fields = [
            "platform", "media_type", "environment", "geography",
            "categories", "languages", "affinities", "gender",
            "age", "income", "video_quality_tier",
            "inventory_quality_tier", "advertising_eligibility",
            "cpm_quality_status", "data_confidence", "cpm_max",
        ]

        prompt = f"""
You are the campaign brief interpreter for SpendOptix, an Indian advertising
inventory planning application.

Convert the campaign brief into filter suggestions.

Rules:
- Return only valid JSON with keys "filters" and "assumptions".
- "filters" must be an object.
- Use only these filter fields: {json.dumps(allowed_fields)}.
- For categorical filters, use only the exact values in the supplied options.
- Multiple selected values must be arrays.
- cpm_max must be a non-negative number.
- Interpret "women" as Female, not Male.
- Interpret "premium video" as media_type Video and video_quality_tier Premium.
- Premium is a valid requested tier even if absent from current inventory options.
- Do not invent categories, languages, platforms, or other filter values.
- Do not invent inventory properties, prices, reach, or match counts.
- Do not silently relax or remove campaign constraints.
- If a phrase is ambiguous, explain the assumption rather than guessing.
- Do not treat a budget as a CPM unless the brief explicitly says CPM.

Available inventory filter values:
{json.dumps(options, ensure_ascii=False)}

Campaign brief:
{json.dumps(brief, ensure_ascii=False)}
"""

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + urllib.parse.quote(self.model, safe="")
            + ":generateContent?key="
            + urllib.parse.quote(self.api_key, safe="")
        )

        body = {
            "contents": [{
                "role": "user",
                "parts": [{"text": prompt}],
            }],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "maxOutputTokens": 1200,
            },
        }

        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(request, timeout=30) as response:
            response_data = json.loads(response.read().decode("utf-8"))

        candidates = response_data.get("candidates", [])
        if not candidates:
            raise ValueError("Gemini returned no candidates.")

        parts = candidates[0].get("content", {}).get("parts", [])
        response_text = "".join(
            part.get("text", "") for part in parts
        ).strip()

        if not response_text:
            raise ValueError("Gemini returned empty content.")

        parsed = json.loads(response_text)
        filters = parsed.get("filters", {})
        assumptions = parsed.get("assumptions", [])

        if not isinstance(filters, dict):
            raise ValueError("Gemini filters must be a JSON object.")

        if not isinstance(assumptions, list):
            assumptions = []

        return {
            "filters": filters,
            "assumptions": [
                str(item) for item in assumptions[:10]
            ],
            "provider": "gemini",
        }


def extract_planning_context(brief: str) -> dict[str, Any]:
    """Extract non-filter planning inputs without confusing budget and CPM."""
    context: dict[str, Any] = {}

    patterns = [
        r"(?:campaign|monthly|total)?\s*budget\s*(?:of|is|:)?\s*(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.\d+)?)",
        r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.\d+)?)\s*budget",
    ]

    for pattern in patterns:
        match = re.search(pattern, brief, re.IGNORECASE)
        if match:
            context["budget_inr"] = float(match.group(1).replace(",", ""))
            break

    return context


def create_ai_provider():
    """Select provider explicitly; default to mock until Gemini is enabled."""
    import os

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    selected = os.getenv("SPENDOPTIX_AI_PROVIDER", "mock").strip().lower()

    if selected == "mock":
        return MockAIProvider()

    if selected == "gemini":
        return ConfiguredAIProvider()

    raise ValueError(
        "SPENDOPTIX_AI_PROVIDER must be either 'mock' or 'gemini'."
    )
