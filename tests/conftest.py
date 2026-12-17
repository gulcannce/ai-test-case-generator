from __future__ import annotations

import pytest

from tcgen.llm import MockLLMClient
from tcgen.models import GeneratedSuite, UserStory
from tcgen.prompts import generator_prompt
from tcgen.story import parse_story

STORY_MD = """\
# Password reset
As a registered user
I want to reset my password
So that I can regain access to my account

## Acceptance Criteria
- A reset link is emailed within 1 minute
- The link expires after 30 minutes
- The new password must be at least 12 characters
"""


@pytest.fixture
def story() -> UserStory:
    return parse_story(STORY_MD)


@pytest.fixture
def mock_client() -> MockLLMClient:
    return MockLLMClient()


@pytest.fixture
def suite(story: UserStory, mock_client: MockLLMClient) -> GeneratedSuite:
    return mock_client.generate_structured(
        system="", prompt=generator_prompt(story), schema=GeneratedSuite
    )


def scenario_dict(**overrides) -> dict:
    base = {
        "name": "Reset link is sent",
        "type": "positive",
        "priority": "high",
        "covers": ["AC-1"],
        "steps": [
            {"keyword": "Given", "text": 'a user "ana@example.com" exists'},
            {"keyword": "When", "text": "she requests a password reset"},
            {"keyword": "Then", "text": "a reset email arrives within 60 seconds"},
        ],
    }
    base.update(overrides)
    return base


def suite_dict(scenarios: list[dict] | None = None, **overrides) -> dict:
    base = {
        "feature_name": "Password reset",
        "feature_description": "As a user I want to reset my password",
        "scenarios": scenarios if scenarios is not None else [scenario_dict()],
        "edge_cases": [],
        "definition_of_done": ["All scenarios pass"],
        "open_questions": [],
    }
    base.update(overrides)
    return base
