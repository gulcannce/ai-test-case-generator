"""Golden-file regression test: the committed example outputs must match what the offline
mock provider generates today. Regenerate with `make examples` after intentional changes."""

from __future__ import annotations

from pathlib import Path

import pytest

from tcgen.exporters import FORMATS, render
from tcgen.generator import run
from tcgen.llm import MockLLMClient
from tcgen.story import load_story

EXAMPLES = Path(__file__).parents[1] / "examples"
STORIES = sorted(EXAMPLES.glob("*.md"))


@pytest.mark.parametrize("story_path", STORIES, ids=lambda p: p.stem)
@pytest.mark.parametrize("fmt", FORMATS)
def test_committed_output_is_up_to_date(story_path, fmt):
    expected = (EXAMPLES / "output" / f"{story_path.stem}.{fmt}").read_text(encoding="utf-8")
    result = run(load_story(story_path), MockLLMClient())
    assert render(result, fmt) == expected, "run `make examples` to refresh the golden files"
