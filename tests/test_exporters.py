from __future__ import annotations

import json

import pytest
from gherkin.parser import Parser

from tcgen.exporters import render, to_feature, write_outputs
from tcgen.generator import run
from tcgen.models import GeneratedSuite, GenerationResult
from tests.conftest import scenario_dict, suite_dict


@pytest.fixture
def result(story, mock_client) -> GenerationResult:
    return run(story, mock_client)


def test_feature_is_valid_gherkin_with_every_scenario(result):
    doc = Parser().parse(to_feature(result.suite))
    children = doc["feature"]["children"]
    assert doc["feature"]["name"] == "Password reset"
    assert [c["scenario"]["name"] for c in children] == [s.name for s in result.suite.scenarios]


def test_tags_carry_type_priority_and_ac(result):
    doc = Parser().parse(to_feature(result.suite))
    first = doc["feature"]["children"][0]["scenario"]
    assert [t["name"] for t in first["tags"]] == ["@positive", "@high", "@AC-1"]


def test_outline_has_examples(result):
    doc = Parser().parse(to_feature(result.suite))
    outlines = [c["scenario"] for c in doc["feature"]["children"] if c["scenario"]["examples"]]
    assert outlines
    assert all(o["keyword"] == "Scenario Outline" for o in outlines)
    header = outlines[0]["examples"][0]["tableHeader"]["cells"]
    assert [c["value"] for c in header] == ["value", "result"]


def test_table_cells_are_escaped():
    scenario = scenario_dict(
        steps=[
            {"keyword": "Given", "text": "a user"},
            {"keyword": "When", "text": "she types <input>"},
            {"keyword": "Then", "text": "the field shows <input>"},
        ],
        examples={"headers": ["input"], "rows": [["a|b"], ["back\\slash"]]},
    )
    suite = GeneratedSuite.model_validate(suite_dict([scenario]))
    doc = Parser().parse(to_feature(suite))
    rows = doc["feature"]["children"][0]["scenario"]["examples"][0]["tableBody"]
    assert [r["cells"][0]["value"] for r in rows] == ["a|b", "back\\slash"]


def test_json_round_trips(result):
    data = json.loads(render(result, "json"))
    assert GenerationResult.model_validate(data) == result


def test_markdown_report_sections(result):
    md = render(result, "md")
    for heading in ("## User story", "## Quality score:", "## Scenarios", "## Definition of Done"):
        assert heading in md
    assert "| AC-1 |" in md


def test_markdown_marks_uncovered_criteria(story):
    from tcgen.critic import evaluate

    suite = GeneratedSuite.model_validate(suite_dict())
    result = GenerationResult(
        story=story, suite=suite, quality=evaluate(story, suite), provider="t", model="t"
    )
    assert "| AC-2 | The link expires after 30 minutes | **none** |" in render(result, "md")


def test_unknown_format(result):
    with pytest.raises(ValueError, match="unknown format"):
        render(result, "xml")


def test_write_outputs(result, tmp_path):
    paths = write_outputs(result, tmp_path / "out", "story", ["feature", "json", "md"])
    assert [p.name for p in paths] == ["story.feature", "story.json", "story.md"]
    assert all(p.read_text(encoding="utf-8") for p in paths)
