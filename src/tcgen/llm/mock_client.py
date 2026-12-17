"""Deterministic offline provider.

It needs no network and no API key, and it returns the same output for the same story
every time, which makes it suitable for demos, CI and tests. It is a rule-based template
engine, not a language model: the suites it produces are a structurally valid baseline,
and the critic is expected to flag their generic wording.
"""

from __future__ import annotations

import re

from tcgen.llm.base import BaseLLMClient, LLMError, T
from tcgen.models import (
    AcceptanceCriterion,
    CriticReview,
    EdgeCase,
    ExamplesTable,
    GeneratedSuite,
    Keyword,
    Priority,
    Scenario,
    ScenarioType,
    Step,
    UserStory,
)
from tcgen.prompts import STORY_TAG
from tcgen.story import parse_story

# A boundary is generated only for an explicit limit ("at least 50 EUR", "up to a maximum
# of 5", "within 2 minutes"). Bare numbers such as "returns 200" or "costs 1" are ignored,
# because the template engine cannot tell which side of them is allowed.
_LIMIT = re.compile(
    r"\b(?P<kind>at least|a minimum of|minimum of|no fewer than|up to(?: a maximum of)?|"
    r"a maximum of|maximum of|at most|no more than|within)\s+"
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>%|[A-Za-z]+)?",
    re.IGNORECASE,
)
_COUNTABLE = {"second", "minute", "hour", "day", "item", "attempt", "character", "point"}
_MIN_KINDS = ("at least", "a minimum of", "minimum of", "no fewer than")
_VAGUE = re.compile(
    r"\b(quickly|fast|appropriate|properly|valid|user-friendly|etc|some|reasonable)\b",
    re.IGNORECASE,
)


def _extract(tag: str, text: str) -> str:
    match = re.search(rf"<{tag}>\n(.*?)\n</{tag}>", text, re.DOTALL)
    if not match:
        raise LLMError(f"mock client: no <{tag}> block in prompt")
    return match.group(1)


def _short(text: str, limit: int = 60) -> str:
    text = text.rstrip(". ")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".")
    if len(text) > 1 and text[1].isupper():  # keep acronyms such as "POST" or "API"
        return text
    return text[:1].lower() + text[1:]


def _fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else f"{n:g}"


class MockLLMClient(BaseLLMClient):
    provider = "mock"

    def __init__(self, model: str | None = None) -> None:
        super().__init__(model or "rule-based-v1")

    def generate_structured(self, *, system: str, prompt: str, schema: type[T]) -> T:
        story = parse_story(_extract(STORY_TAG, prompt))
        if schema is GeneratedSuite:
            return schema.model_validate(_build_suite(story).model_dump())
        if schema is CriticReview:
            return schema(
                missing_edge_cases=[],
                vague_steps=[],
                summary=(
                    "Offline mock reviewer: no language-model review was performed. "
                    "Scores and suggestions come from the deterministic rule-based critic."
                ),
            )
        raise LLMError(f"mock client cannot produce {schema.__name__}")


def _build_suite(story: UserStory) -> GeneratedSuite:
    scenarios: list[Scenario] = []
    edge_cases: list[EdgeCase] = []

    for ac in story.acceptance_criteria:
        scenarios.append(_positive(ac))
        scenarios.append(_negative(ac))
        boundary = _boundary(ac)
        if boundary:
            scenarios.append(boundary)
            edge_cases.append(
                EdgeCase(
                    description=f"Values just around the limit in {ac.id}",
                    risk="Off-by-one comparisons (< vs <=) are a common source of defects.",
                    covered_by=[boundary.name],
                )
            )

    first = story.acceptance_criteria[0].id
    double = Scenario(
        name="Repeating the action in quick succession applies it once",
        type=ScenarioType.EDGE_CASE,
        priority=Priority.MEDIUM,
        covers=[first],
        steps=[
            Step(keyword=Keyword.GIVEN, text=f'the user is ready to complete "{story.title}"'),
            Step(
                keyword=Keyword.WHEN, text="the user triggers the same action twice within 1 second"
            ),
            Step(keyword=Keyword.THEN, text="the action is applied exactly once"),
            Step(
                keyword=Keyword.AND, text="the second request receives the same result as the first"
            ),
        ],
    )
    unauthenticated = Scenario(
        name="Unauthenticated access is rejected",
        type=ScenarioType.SECURITY,
        priority=Priority.HIGH,
        covers=[first],
        steps=[
            Step(keyword=Keyword.GIVEN, text="a client without a valid session or token"),
            Step(keyword=Keyword.WHEN, text=f'the client calls the "{story.title}" flow directly'),
            Step(keyword=Keyword.THEN, text="access is denied with an authentication error"),
            Step(keyword=Keyword.AND, text="no data from any account is returned"),
        ],
    )
    other_account = Scenario(
        name="A user cannot act on another user's resources",
        type=ScenarioType.SECURITY,
        priority=Priority.HIGH,
        covers=[first],
        steps=[
            Step(keyword=Keyword.GIVEN, text='user "alice" is signed in'),
            Step(keyword=Keyword.AND, text='a resource owned by user "bob" exists'),
            Step(
                keyword=Keyword.WHEN, text="alice repeats the flow with bob's resource identifier"
            ),
            Step(keyword=Keyword.THEN, text="access is denied with an authorisation error"),
            Step(keyword=Keyword.AND, text="bob's resource is unchanged"),
        ],
    )
    scenarios += [double, unauthenticated, other_account]
    edge_cases += [
        EdgeCase(
            description="Double submission (double click, client retry, flaky network)",
            risk="Duplicate side effects such as double charges or duplicate records.",
            covered_by=[double.name],
        ),
        EdgeCase(
            description="Insecure direct object reference",
            risk="Changing an identifier in the request exposes or alters another user's data.",
            covered_by=[other_account.name],
        ),
    ]

    open_questions = [
        f'{ac.id} uses imprecise wording ("{m.group(0)}"): what is the measurable expectation?'
        for ac in story.acceptance_criteria
        if (m := _VAGUE.search(ac.text))
    ]
    if not open_questions:
        open_questions.append("Are there limits (rates, sizes, amounts) not stated in the story?")

    return GeneratedSuite(
        feature_name=story.title,
        feature_description=story.narrative,
        scenarios=scenarios,
        edge_cases=edge_cases,
        definition_of_done=[
            "Every acceptance criterion is covered by at least one passing automated scenario",
            "All @high priority scenarios run in CI on every pull request",
            "Negative and security scenarios assert both the error and the absence of side effects",
            "Open questions are answered by the product owner and reflected in the story",
            "No open critical or major defects against this story",
        ],
        open_questions=open_questions,
    )


def _positive(ac: AcceptanceCriterion) -> Scenario:
    return Scenario(
        name=f"{ac.id} — {_short(ac.text)}",
        type=ScenarioType.POSITIVE,
        priority=Priority.HIGH,
        covers=[ac.id],
        steps=[
            Step(keyword=Keyword.GIVEN, text=f"the preconditions for {ac.id} are met"),
            Step(keyword=Keyword.WHEN, text=f"the user completes the flow described in {ac.id}"),
            Step(keyword=Keyword.THEN, text=_sentence(ac.text)),
        ],
    )


def _negative(ac: AcceptanceCriterion) -> Scenario:
    return Scenario(
        name=f"{ac.id} — rule holds when the flow is attempted incorrectly",
        type=ScenarioType.NEGATIVE,
        priority=Priority.MEDIUM,
        covers=[ac.id],
        steps=[
            Step(keyword=Keyword.GIVEN, text=f"the preconditions for {ac.id} are not met"),
            Step(keyword=Keyword.WHEN, text=f"the user attempts the flow described in {ac.id}"),
            Step(keyword=Keyword.THEN, text="the attempt is rejected with an error message"),
            Step(keyword=Keyword.AND, text="no state is changed"),
        ],
    )


def _boundary(ac: AcceptanceCriterion) -> Scenario | None:
    match = _LIMIT.search(ac.text)
    if not match:
        return None
    raw = match.group("num")
    limit = float(raw)
    unit_word = match.group("unit") or ""
    if unit_word.lower() in {"and", "or", "per", "the", "a", "an", "to", "of"}:
        unit_word = ""
    unit = unit_word if unit_word == "%" else (f" {unit_word}" if unit_word else "")
    step = 0.01 if "." in raw else 1
    is_minimum = match.group("kind").lower() in _MIN_KINDS
    kind = "minimum" if is_minimum else "maximum"
    below, above = ("violated", "satisfied") if is_minimum else ("satisfied", "violated")

    countable = unit_word.lower().rstrip("s") in _COUNTABLE

    def cell(value: float) -> str:
        text = _fmt(round(value, 2))
        if not countable:
            return text + unit
        singular = unit.rstrip("s")
        return text + (singular if value == 1 else singular + "s")  # 1 minute, 2 minutes

    rows = [
        [cell(limit - step), below],
        [cell(limit), "satisfied"],
        [cell(limit + step), above],
    ]
    return Scenario(
        name=f"{ac.id} — boundary values around {_fmt(limit)}{unit}",
        type=ScenarioType.BOUNDARY,
        priority=Priority.HIGH,
        covers=[ac.id],
        steps=[
            Step(
                keyword=Keyword.GIVEN,
                text=f"{ac.id} sets a {kind} of {_fmt(limit)}{unit}",
            ),
            Step(keyword=Keyword.WHEN, text="the measured value is <value>"),
            Step(keyword=Keyword.THEN, text=f"{ac.id} is <result>"),
        ],
        examples=ExamplesTable(headers=["value", "result"], rows=rows),
    )
