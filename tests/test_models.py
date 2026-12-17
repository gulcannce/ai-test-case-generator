from __future__ import annotations

import pytest
from pydantic import ValidationError

from tcgen.models import GeneratedSuite, Scenario, ScenarioType
from tests.conftest import scenario_dict, suite_dict


def test_valid_suite_parses():
    suite = GeneratedSuite.model_validate(suite_dict())
    assert suite.scenarios[0].type is ScenarioType.POSITIVE


def test_json_schema_is_generated_for_providers():
    schema = GeneratedSuite.model_json_schema()
    assert {"scenarios", "edge_cases", "definition_of_done"} <= set(schema["required"])
    assert "Keyword" in schema["$defs"]


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ([], "has no steps"),
        (
            [{"keyword": "And", "text": "x"}, {"keyword": "When", "text": "y"}],
            "cannot start with And",
        ),
        ([{"keyword": "Then", "text": "x"}], "must start with Given or When"),
        ([{"keyword": "Given", "text": "x"}, {"keyword": "Then", "text": "y"}], "no When step"),
        ([{"keyword": "Given", "text": "x"}, {"keyword": "When", "text": "y"}], "no Then step"),
    ],
)
def test_gherkin_structure_is_enforced(steps, message):
    with pytest.raises(ValidationError, match=message):
        Scenario.model_validate(scenario_dict(steps=steps))


def test_unknown_keyword_is_rejected():
    steps = [{"keyword": "Givne", "text": "x"}, {"keyword": "When", "text": "y"}]
    with pytest.raises(ValidationError):
        Scenario.model_validate(scenario_dict(steps=steps))


def test_step_text_must_not_repeat_keyword():
    steps = scenario_dict()["steps"]
    steps[0] = {"keyword": "Given", "text": "Given a user"}
    with pytest.raises(ValidationError, match="must not repeat the keyword"):
        Scenario.model_validate(scenario_dict(steps=steps))


def test_step_whitespace_is_normalised():
    steps = scenario_dict()["steps"]
    steps[0] = {"keyword": "Given", "text": "  a   user\n exists "}
    assert Scenario.model_validate(scenario_dict(steps=steps)).steps[0].text == "a user exists"


def _outline(headers, rows, when="the password <pw> is submitted"):
    return scenario_dict(
        steps=[
            {"keyword": "Given", "text": "a reset link"},
            {"keyword": "When", "text": when},
            {"keyword": "Then", "text": "it is <result>"},
        ],
        examples={"headers": headers, "rows": rows},
    )


def test_outline_with_matching_placeholders():
    s = Scenario.model_validate(_outline(["pw", "result"], [["11 chars", "rejected"]]))
    assert s.is_outline


def test_placeholder_without_column_is_rejected():
    with pytest.raises(ValidationError, match="without columns"):
        Scenario.model_validate(_outline(["result"], [["rejected"]]))


def test_unused_column_is_rejected():
    with pytest.raises(ValidationError, match="no step uses"):
        Scenario.model_validate(_outline(["pw", "result", "extra"], [["a", "b", "c"]]))


def test_ragged_examples_row_is_rejected():
    with pytest.raises(ValidationError, match="row 1 has 1 cells, expected 2"):
        Scenario.model_validate(_outline(["pw", "result"], [["only one"]]))


def test_placeholders_without_examples_are_rejected():
    steps = scenario_dict()["steps"]
    steps[1] = {"keyword": "When", "text": "she submits <pw>"}
    with pytest.raises(ValidationError, match="has no examples"):
        Scenario.model_validate(scenario_dict(steps=steps))


def test_duplicate_scenario_names_are_rejected():
    with pytest.raises(ValidationError, match="must be unique"):
        GeneratedSuite.model_validate(suite_dict([scenario_dict(), scenario_dict()]))


def test_edge_case_must_reference_existing_scenario():
    data = suite_dict(edge_cases=[{"description": "x", "risk": "y", "covered_by": ["Nope"]}])
    with pytest.raises(ValidationError, match="unknown scenarios"):
        GeneratedSuite.model_validate(data)


def test_check_against_flags_unknown_and_missing_ac_ids(story):
    suite = GeneratedSuite.model_validate(
        suite_dict([scenario_dict(covers=["AC-9"]), scenario_dict(name="other", covers=[])])
    )
    problems = suite.check_against(story)
    assert any("AC-9" in p for p in problems)
    assert any("does not reference" in p for p in problems)
