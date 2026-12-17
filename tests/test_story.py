from __future__ import annotations

import pytest

from tcgen.story import StoryParseError, load_story, parse_story


def test_markdown_story(story):
    assert story.title == "Password reset"
    assert story.narrative.startswith("As a registered user")
    assert story.ac_ids == ["AC-1", "AC-2", "AC-3"]


def test_plain_text_story_without_headings():
    story = parse_story(
        "Shopping cart\nAs a shopper\nI want to remove items\n\n"
        "Acceptance Criteria:\n1. Removing an item updates the total\n"
        "2) The cart can be emptied\n   in one action\n"
    )
    assert story.title == "Shopping cart"
    assert story.narrative == "As a shopper\nI want to remove items"
    assert [ac.text for ac in story.acceptance_criteria] == [
        "Removing an item updates the total",
        "The cart can be emptied in one action",
    ]


def test_checkbox_bullets_and_notes_are_kept():
    story = parse_story(
        "# T\nAs a user\n## Acceptance criteria\n- [ ] first\n- [x] second\n## Notes\nPSP may time out"
    )
    assert [ac.text for ac in story.acceptance_criteria] == ["first", "second"]
    assert "PSP may time out" in story.notes


def test_missing_acceptance_criteria():
    with pytest.raises(StoryParseError, match="No acceptance criteria"):
        parse_story("# T\nAs a user I want things")


def test_missing_narrative():
    with pytest.raises(StoryParseError, match="no narrative"):
        parse_story("# T\n## Acceptance Criteria\n- one")


def test_round_trip_through_prompt_markdown(story):
    assert parse_story(story.to_prompt_markdown()) == story


def test_all_examples_parse():
    from pathlib import Path

    paths = sorted(Path(__file__).parents[1].joinpath("examples").glob("*.md"))
    assert len(paths) == 3
    for path in paths:
        assert len(load_story(path).acceptance_criteria) >= 5
