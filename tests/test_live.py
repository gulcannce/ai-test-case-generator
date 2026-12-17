"""Optional tests against real providers. Skipped by default (see `addopts` in pyproject).

ANTHROPIC_API_KEY=... pytest -m live
"""

from __future__ import annotations

import os

import pytest

from tcgen.generator import run
from tcgen.llm import get_client

pytestmark = pytest.mark.live


@pytest.mark.parametrize(
    ("provider", "env"), [("anthropic", "ANTHROPIC_API_KEY"), ("openai", "OPENAI_API_KEY")]
)
def test_real_provider_produces_valid_suite(provider, env, story):
    if not os.getenv(env):
        pytest.skip(f"{env} is not set")
    result = run(story, get_client(provider))
    assert result.suite.check_against(story) == []
    assert result.quality.uncovered_criteria == []
