"""Provider layer tests. Real SDKs are replaced by small fakes, so no network or key is used."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from tcgen.llm import LLMError, MockLLMClient, get_client
from tcgen.llm.anthropic_client import AnthropicClient
from tcgen.llm.openai_client import OpenAIClient
from tcgen.models import CriticReview, GeneratedSuite, ScenarioType
from tcgen.prompts import generator_prompt
from tests.conftest import suite_dict

# --- factory ------------------------------------------------------------------------------


def test_default_provider_is_mock(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(get_client(), MockLLMClient)


def test_provider_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", " MOCK ")
    assert get_client().provider == "mock"


def test_explicit_provider_wins_over_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert get_client("mock").provider == "mock"


def test_unknown_provider(monkeypatch):
    with pytest.raises(LLMError, match="Unknown LLM_PROVIDER 'gemini'"):
        get_client("gemini")


def test_anthropic_model_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test")
    assert AnthropicClient(client=object()).model == "claude-test"


def test_openai_explicit_model_wins(monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "from-env")
    assert OpenAIClient(model="explicit", client=object()).model == "explicit"


# --- mock ---------------------------------------------------------------------------------


def test_mock_is_deterministic(story, mock_client):
    prompt = generator_prompt(story)
    a = mock_client.generate_structured(system="", prompt=prompt, schema=GeneratedSuite)
    b = mock_client.generate_structured(system="", prompt=prompt, schema=GeneratedSuite)
    assert a == b


def test_mock_suite_is_valid_and_covers_every_type(story, suite):
    assert suite.check_against(story) == []
    types = {s.type for s in suite.scenarios}
    assert {ScenarioType.POSITIVE, ScenarioType.NEGATIVE, ScenarioType.SECURITY} <= types
    covered = {c for s in suite.scenarios for c in s.covers}
    assert covered == set(story.ac_ids)


def test_mock_boundary_only_for_explicit_limits(suite):
    outlines = [s for s in suite.scenarios if s.type is ScenarioType.BOUNDARY]
    # "within 1 minute" and "at least 12 characters" are limits; "after 30 minutes" is not.
    assert sorted(o.covers[0] for o in outlines) == ["AC-1", "AC-3"]
    minimum = next(o for o in outlines if o.covers == ["AC-3"])
    assert minimum.examples.rows == [
        ["11 characters", "violated"],
        ["12 characters", "satisfied"],
        ["13 characters", "satisfied"],
    ]
    maximum = next(o for o in outlines if o.covers == ["AC-1"])
    assert maximum.examples.rows == [
        ["0 minutes", "satisfied"],
        ["1 minute", "satisfied"],
        ["2 minutes", "violated"],
    ]


def test_mock_review_is_honest_about_being_offline(story, mock_client):
    from tcgen.prompts import critic_prompt

    review = mock_client.generate_structured(
        system="", prompt=critic_prompt(story, _suite(story, mock_client)), schema=CriticReview
    )
    assert review.missing_edge_cases == []
    assert "no language-model review" in review.summary


def test_mock_requires_story_block(mock_client):
    with pytest.raises(LLMError, match="no <user_story> block"):
        mock_client.generate_structured(system="", prompt="hi", schema=GeneratedSuite)


def _suite(story, client):
    return client.generate_structured(
        system="", prompt=generator_prompt(story), schema=GeneratedSuite
    )


# --- anthropic ----------------------------------------------------------------------------


class FakeAnthropicMessages:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def _anthropic(response=None, error=None):
    messages = FakeAnthropicMessages(response, error)
    return AnthropicClient(
        model="claude-opus-5-5", client=SimpleNamespace(messages=messages)
    ), messages


def test_anthropic_returns_parsed_output():
    expected = GeneratedSuite.model_validate(suite_dict())
    client, messages = _anthropic(SimpleNamespace(stop_reason="end_turn", parsed_output=expected))
    assert client.generate_structured(system="sys", prompt="p", schema=GeneratedSuite) == expected
    call = messages.calls[0]
    assert call["output_format"] is GeneratedSuite
    assert call["system"] == "sys"
    assert call["model"] == "claude-opus-5-5"


@pytest.mark.parametrize(
    ("stop_reason", "message"), [("refusal", "declined"), ("max_tokens", "truncated")]
)
def test_anthropic_stop_reasons(stop_reason, message):
    client, _ = _anthropic(SimpleNamespace(stop_reason=stop_reason, parsed_output=None))
    with pytest.raises(LLMError, match=message):
        client.generate_structured(system="", prompt="", schema=GeneratedSuite)


def test_anthropic_sdk_errors_are_wrapped():
    client, _ = _anthropic(error=RuntimeError("boom"))
    with pytest.raises(LLMError, match="Anthropic request failed: boom"):
        client.generate_structured(system="", prompt="", schema=GeneratedSuite)


# --- openai -------------------------------------------------------------------------------


def _openai(content: str, finish_reason: str = "stop"):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        message = SimpleNamespace(content=content)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message, finish_reason=finish_reason)]
        )

    sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return OpenAIClient(model="gpt-test", client=sdk), calls


def test_openai_validates_json_locally():
    client, calls = _openai(json.dumps(suite_dict()))
    suite = client.generate_structured(system="sys", prompt="p", schema=GeneratedSuite)
    assert suite.feature_name == "Password reset"
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert '"scenarios"' in calls[0]["messages"][0]["content"]  # schema is in the prompt


def test_openai_schema_violation_becomes_llm_error():
    client, _ = _openai(json.dumps({"feature_name": "x"}))
    with pytest.raises(LLMError, match="did not match the schema"):
        client.generate_structured(system="", prompt="", schema=GeneratedSuite)


def test_openai_truncation():
    client, _ = _openai("{", finish_reason="length")
    with pytest.raises(LLMError, match="truncated"):
        client.generate_structured(system="", prompt="", schema=GeneratedSuite)


@pytest.mark.parametrize(
    ("name", "env", "cls"),
    [
        ("anthropic", "ANTHROPIC_API_KEY", AnthropicClient),
        ("openai", "OPENAI_API_KEY", OpenAIClient),
    ],
)
def test_factory_builds_real_sdk_clients(name, env, cls, monkeypatch):
    pytest.importorskip(name)
    monkeypatch.setenv(env, "test-key-not-used")
    client = get_client(name, model="m")
    assert isinstance(client, cls)
    assert client.provider == name and client.model == "m"


def test_anthropic_schema_is_accepted_by_sdk_transform():
    """The SDK converts the Pydantic model to a strict JSON schema before sending it."""
    transform = pytest.importorskip("anthropic.lib._parse._transform").transform_schema
    for schema in (GeneratedSuite, CriticReview):
        assert transform(schema)["additionalProperties"] is False
