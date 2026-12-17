from __future__ import annotations

import pytest
from pydantic import ValidationError

from tcgen.generator import GenerationError, generate_suite, run
from tcgen.llm import BaseLLMClient, LLMError
from tcgen.models import GeneratedSuite
from tests.conftest import scenario_dict, suite_dict


class ScriptedClient(BaseLLMClient):
    """Returns (or raises) the scripted items in order and records every prompt."""

    provider = "scripted"

    def __init__(self, *script):
        super().__init__("scripted-1")
        self.script, self.prompts = list(script), []

    def generate_structured(self, *, system, prompt, schema):
        self.prompts.append(prompt)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return schema.model_validate(item)


def _valid():
    return suite_dict([scenario_dict(name=f"s{i}", covers=[f"AC-{i}"]) for i in (1, 2, 3)])


def test_first_attempt_success(story):
    client = ScriptedClient(_valid())
    suite, attempts = generate_suite(story, client)
    assert attempts == 1
    assert len(suite.scenarios) == 3


def test_retries_with_feedback_on_unknown_ac(story):
    bad = suite_dict([scenario_dict(covers=["AC-42"])])
    client = ScriptedClient(bad, _valid())
    _, attempts = generate_suite(story, client)
    assert attempts == 2
    assert "rejected by validation" not in client.prompts[0]
    assert "AC-42" in client.prompts[1]
    assert "valid ids are ['AC-1', 'AC-2', 'AC-3']" in client.prompts[1]


def test_retries_on_schema_and_provider_errors(story):
    invalid = suite_dict([scenario_dict(steps=[{"keyword": "Then", "text": "x"}])])
    client = ScriptedClient(invalid, LLMError("rate limited"), _valid())
    _, attempts = generate_suite(story, client)
    assert attempts == 3
    assert "must start with Given or When" in client.prompts[1]
    assert "rate limited" in client.prompts[2]


def test_gives_up_after_max_attempts(story):
    client = ScriptedClient(LLMError("a"), LLMError("b"))
    with pytest.raises(GenerationError, match="after 2 attempt"):
        generate_suite(story, client, max_attempts=2)


def test_run_attaches_quality_and_metadata(story, mock_client):
    result = run(story, mock_client)
    assert result.provider == "mock"
    assert result.quality is not None
    assert 0 <= result.quality.overall <= 100


def test_run_without_critic(story, mock_client):
    assert run(story, mock_client, evaluate_quality=False).quality is None


def test_validation_error_type_is_handled(story):
    # A ValidationError raised by the provider itself (not wrapped) must also trigger a retry.
    try:
        GeneratedSuite.model_validate({})
    except ValidationError as exc:
        err = exc
    client = ScriptedClient(err, _valid())
    assert generate_suite(story, client)[1] == 2
