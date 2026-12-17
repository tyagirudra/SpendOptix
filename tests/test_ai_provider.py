import json
from app.ai import ConfiguredAIProvider, extract_planning_context


def test_budget_is_not_mistaken_for_cpm():
    context = extract_planning_context(
        "Run a campaign with a total budget of ₹50,000."
    )
    assert context["budget_inr"] == 50000
    assert "cpm_max" not in context


def test_budget_and_cpm_are_separate():
    context = extract_planning_context(
        "Campaign budget ₹1,00,000 and CPM under ₹250."
    )
    assert context["budget_inr"] == 100000
    assert "cpm_max" not in context


def test_no_budget_returns_empty_context():
    assert extract_planning_context("Target women aged 25-34.") == {}


def test_gemini_response_is_parsed_without_network(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    provider = ConfiguredAIProvider()

    response_payload = {
        "candidates": [{
            "content": {
                "parts": [{
                    "text": json.dumps({
                        "filters": {
                            "gender": ["Female"],
                            "age": ["25-34"],
                            "video_quality_tier": ["Premium"],
                        },
                        "assumptions": ["Premium is a strict quality constraint."],
                    })
                }]
            }
        }]
    }

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(response_payload).encode("utf-8")

    def fake_urlopen(request, timeout):
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    result = provider._interpret_with_gemini(
        "Reach women aged 25-34 on premium video.",
        {"gender": ["Female", "Male"], "age": ["25-34"]},
    )

    assert result["provider"] == "gemini"
    assert result["filters"]["gender"] == ["Female"]
    assert result["filters"]["video_quality_tier"] == ["Premium"]


def test_gemini_invalid_json_raises(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    provider = ConfiguredAIProvider()

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"candidates":[{"content":{"parts":[{"text":"not-json"}]}}]}'

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: FakeResponse(),
    )

    import pytest
    with pytest.raises(json.JSONDecodeError):
        provider._interpret_with_gemini(
            "Target women.",
            {"gender": ["Female", "Male"]},
        )
