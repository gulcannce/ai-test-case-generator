from __future__ import annotations

from tcgen import critic
from tcgen.critic import checklist_suggestions, evaluate
from tcgen.llm import BaseLLMClient, LLMError
from tcgen.models import CriticReview, GeneratedSuite, ScenarioType, SuggestedEdgeCase
from tests.conftest import scenario_dict, suite_dict

CONCRETE_STEPS = [
    {"keyword": "Given", "text": 'a user "ana@example.com" exists'},
    {"keyword": "When", "text": "she requests a password reset"},
    {"keyword": "Then", "text": "a reset email arrives within 60 seconds"},
]


def _suite(*scenarios) -> GeneratedSuite:
    return GeneratedSuite.model_validate(suite_dict(list(scenarios)))


def test_scores_are_bounded_and_weighted(story, suite):
    report = evaluate(story, suite)
    weights = {c.name: c.weight for c in report.criteria}
    assert set(weights) == {"Coverage", "Specificity", "Gherkin Syntax"}
    assert abs(sum(weights.values()) - 1) < 1e-9
    expected = round(sum(c.score * c.weight for c in report.criteria))
    assert report.overall == expected


def test_uncovered_criteria_and_missing_types(story):
    report = evaluate(story, _suite(scenario_dict()))
    assert report.uncovered_criteria == ["AC-2", "AC-3"]
    messages = [f.message for f in report.findings]
    assert "AC-2 has no scenario" in messages
    assert "no security scenario in the suite" in messages
    # 1/3 ACs and 1/4 types: 100 * (0.7 * 1/3 + 0.3 * 1/4) = 30.8
    assert report.score("Coverage") == 31


def test_full_coverage(story):
    by_type = {"positive": "AC-1", "negative": "AC-2", "boundary": "AC-3", "security": "AC-1"}
    scenarios = [
        scenario_dict(name=t, type=t, covers=[ac], steps=CONCRETE_STEPS)
        for t, ac in by_type.items()
    ]
    assert evaluate(story, _suite(*scenarios)).score("Coverage") == 100


def test_specificity_rewards_concrete_assertions(story):
    concrete = evaluate(story, _suite(scenario_dict(steps=CONCRETE_STEPS)))
    vague_steps = [
        {"keyword": "Given", "text": "valid data"},
        {"keyword": "When", "text": "the user submits the form"},
        {"keyword": "Then", "text": "it works correctly"},
    ]
    vague = evaluate(story, _suite(scenario_dict(steps=vague_steps)))
    assert concrete.score("Specificity") == 100
    assert vague.score("Specificity") < 50
    assert any('"it works correctly"' in f.message for f in vague.findings)


def test_and_after_then_counts_as_assertion(story):
    steps = [
        {"keyword": "Given", "text": "a user"},
        {"keyword": "When", "text": "she resets"},
        {"keyword": "Then", "text": "an email is sent"},
        {"keyword": "And", "text": 'the subject is "Reset your password"'},
    ]
    report = evaluate(story, _suite(scenario_dict(steps=steps)))
    assert "1/2 assertions are concrete" in next(
        c.details for c in report.criteria if c.name == "Specificity"
    )


def test_gherkin_style_findings(story):
    steps = [
        {"keyword": "Given", "text": "a user"},
        {"keyword": "When", "text": "she resets"},
        {"keyword": "Then", "text": "an email is sent"},
        {"keyword": "When", "text": "she clicks the link"},
        {"keyword": "Then", "text": "a form opens"},
    ]
    report = evaluate(story, _suite(scenario_dict(steps=steps)))
    assert report.score("Gherkin Syntax") == 0
    assert any("When after a Then" in f.message for f in report.findings)


def test_parser_failure_scores_zero(story, suite, monkeypatch):
    monkeypatch.setattr(critic, "to_feature", lambda _suite: "this is not gherkin")
    report = evaluate(story, suite)
    assert report.score("Gherkin Syntax") == 0
    assert any(f.criterion == "Gherkin Syntax" for f in report.findings)


def test_checklist_is_driven_by_story_and_suite(story):
    from tcgen.story import parse_story

    login = parse_story("# Login\nAs a user\n## Acceptance Criteria\n- Login with a password")
    plain = _suite(scenario_dict())
    assert any("failed sign-in" in s.description for s in checklist_suggestions(login, plain))
    lockout = scenario_dict(
        steps=[
            {"keyword": "Given", "text": "5 failed attempts"},
            {"keyword": "When", "text": "she tries again"},
            {"keyword": "Then", "text": "the account is locked for 15 minutes"},
        ]
    )
    assert not any(
        "failed sign-in" in s.description for s in checklist_suggestions(login, _suite(lockout))
    )


class Reviewer(BaseLLMClient):
    provider = "reviewer"

    def __init__(self, review=None, error=None):
        super().__init__("r1")
        self.review, self.error = review, error

    def generate_structured(self, *, system, prompt, schema):
        assert schema is CriticReview
        assert "<test_suite>" in prompt
        if self.error:
            raise self.error
        return self.review


def test_llm_review_is_merged_and_deduplicated(story, suite):
    extra = SuggestedEdgeCase(
        description="Reset link opened on a second device",
        rationale="Links may be single-use",
        suggested_type=ScenarioType.EDGE_CASE,
    )
    review = CriticReview(
        missing_edge_cases=[extra, extra], vague_steps=["an error is shown"], summary="ok"
    )
    report = evaluate(story, suite, Reviewer(review))
    assert report.missing_edge_cases.count(extra) == 1
    assert report.missing_edge_cases[0] == extra
    assert report.reviewer_summary == "ok"
    assert any("reviewer flagged" in f.message for f in report.findings)


def test_llm_review_failure_does_not_break_scoring(story, suite):
    report = evaluate(story, suite, Reviewer(error=LLMError("timeout")))
    assert report.reviewer_summary == "LLM review skipped: timeout"
    assert report.overall > 0
