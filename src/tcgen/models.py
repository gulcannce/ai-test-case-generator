"""Data models: the parsed user story (input), the generated suite (LLM output) and the
quality report (critic output).

The LLM never writes Gherkin text directly. It returns a `GeneratedSuite`, which Pydantic
validates (including Gherkin structure rules below), and `exporters.py` renders it into
Gherkin deterministically. That keeps the output parseable and lets us check coverage
with plain code instead of trusting the model.

Validation rules live in validators rather than JSON-schema constraints on purpose: the
schema sent to the provider stays simple and portable, and a violation produces a precise
error message that the generator feeds back to the model on retry.
"""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

PLACEHOLDER = re.compile(r"<([^<>\s][^<>]*)>")


class AcceptanceCriterion(BaseModel):
    id: str = Field(description="Stable identifier such as AC-1")
    text: str


class UserStory(BaseModel):
    title: str
    narrative: str = Field(description="The 'As a / I want / So that' text")
    acceptance_criteria: list[AcceptanceCriterion]
    notes: str = ""

    @property
    def ac_ids(self) -> list[str]:
        return [ac.id for ac in self.acceptance_criteria]

    def to_prompt_markdown(self) -> str:
        """Stable Markdown rendering used inside prompts (and re-parsed by the mock client)."""
        lines = [f"# {self.title}", self.narrative, "", "## Acceptance Criteria"]
        lines += [f"- {ac.text}" for ac in self.acceptance_criteria]
        if self.notes:
            lines += ["", "## Notes", self.notes]
        return "\n".join(lines)


class ScenarioType(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    BOUNDARY = "boundary"
    EDGE_CASE = "edge_case"
    SECURITY = "security"


class Priority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Keyword(str, Enum):
    GIVEN = "Given"
    WHEN = "When"
    THEN = "Then"
    AND = "And"
    BUT = "But"


class Step(BaseModel):
    keyword: Keyword
    text: str = Field(description="Step text without the keyword")

    @field_validator("text")
    @classmethod
    def _clean_text(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("step text must not be empty")
        for kw in Keyword:
            if v.lower().startswith(kw.value.lower() + " "):
                raise ValueError(f"step text must not repeat the keyword: {v!r}")
        return v


class ExamplesTable(BaseModel):
    headers: list[str]
    rows: list[list[str]]

    @model_validator(mode="after")
    def _rectangular(self) -> ExamplesTable:
        if not self.headers:
            raise ValueError("examples table needs at least one header")
        if len(set(self.headers)) != len(self.headers):
            raise ValueError(f"examples headers must be unique: {self.headers}")
        if not self.rows:
            raise ValueError("examples table needs at least one row")
        for i, row in enumerate(self.rows, 1):
            if len(row) != len(self.headers):
                raise ValueError(
                    f"examples row {i} has {len(row)} cells, expected {len(self.headers)}"
                )
        return self


class Scenario(BaseModel):
    name: str
    type: ScenarioType
    priority: Priority
    covers: list[str] = Field(description="Acceptance criterion IDs this scenario verifies")
    steps: list[Step]
    examples: ExamplesTable | None = Field(
        default=None,
        description="Only for data-driven scenarios; step text then uses <placeholders>",
    )

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("scenario name must not be empty")
        return v

    @model_validator(mode="after")
    def _gherkin_structure(self) -> Scenario:
        if not self.steps:
            raise ValueError(f"scenario {self.name!r} has no steps")
        first = self.steps[0].keyword
        if first in (Keyword.AND, Keyword.BUT):
            raise ValueError(f"scenario {self.name!r} cannot start with {first.value}")
        if first == Keyword.THEN:
            raise ValueError(f"scenario {self.name!r} must start with Given or When")
        if not any(s.keyword == Keyword.WHEN for s in self.steps):
            raise ValueError(f"scenario {self.name!r} has no When step")
        if not any(s.keyword == Keyword.THEN for s in self.steps):
            raise ValueError(f"scenario {self.name!r} has no Then step (nothing is asserted)")

        used = {m for s in self.steps for m in PLACEHOLDER.findall(s.text)}
        if self.examples is None:
            if used:
                raise ValueError(
                    f"scenario {self.name!r} uses placeholders {sorted(used)} but has no examples"
                )
        else:
            headers = set(self.examples.headers)
            if missing := used - headers:
                raise ValueError(
                    f"scenario {self.name!r} uses placeholders without columns: {sorted(missing)}"
                )
            if unused := headers - used:
                raise ValueError(
                    f"scenario {self.name!r} has example columns no step uses: {sorted(unused)}"
                )
        return self

    @property
    def is_outline(self) -> bool:
        return self.examples is not None


class EdgeCase(BaseModel):
    description: str
    risk: str = Field(description="Why this could fail in production")
    covered_by: list[str] = Field(description="Names of scenarios that exercise this edge case")


class GeneratedSuite(BaseModel):
    feature_name: str
    feature_description: str
    scenarios: list[Scenario]
    edge_cases: list[EdgeCase]
    definition_of_done: list[str]
    open_questions: list[str] = Field(
        description="Ambiguities in the story that a QA engineer should raise with the team"
    )

    @model_validator(mode="after")
    def _references(self) -> GeneratedSuite:
        if not self.scenarios:
            raise ValueError("suite has no scenarios")
        names = [s.name for s in self.scenarios]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(f"scenario names must be unique, duplicated: {dupes}")
        known = set(names)
        for ec in self.edge_cases:
            if unknown := [n for n in ec.covered_by if n not in known]:
                raise ValueError(
                    f"edge case {ec.description!r} references unknown scenarios: {unknown}"
                )
        return self

    def check_against(self, story: UserStory) -> list[str]:
        """Story-dependent checks that a plain model validator cannot do. Returns problems."""
        valid = set(story.ac_ids)
        problems = []
        for s in self.scenarios:
            if not s.covers:
                problems.append(f"scenario {s.name!r} does not reference any acceptance criterion")
            if unknown := [c for c in s.covers if c not in valid]:
                problems.append(
                    f"scenario {s.name!r} references unknown criteria {unknown}; "
                    f"valid ids are {sorted(valid)}"
                )
        return problems


# --- Critic -----------------------------------------------------------------------------


class SuggestedEdgeCase(BaseModel):
    description: str
    rationale: str
    suggested_type: ScenarioType


class CriticReview(BaseModel):
    """What the LLM reviewer returns: qualitative gaps, never the numeric scores."""

    missing_edge_cases: list[SuggestedEdgeCase]
    vague_steps: list[str] = Field(
        description="Step texts that are not concrete enough to automate"
    )
    summary: str


class Finding(BaseModel):
    criterion: str
    message: str


class CriterionScore(BaseModel):
    name: str
    score: int = Field(ge=0, le=100)
    weight: float
    details: str


class QualityReport(BaseModel):
    overall: int = Field(ge=0, le=100)
    criteria: list[CriterionScore]
    findings: list[Finding]
    uncovered_criteria: list[str]
    missing_edge_cases: list[SuggestedEdgeCase]
    reviewer_summary: str = ""

    def score(self, name: str) -> int:
        return next(c.score for c in self.criteria if c.name == name)


class GenerationResult(BaseModel):
    story: UserStory
    suite: GeneratedSuite
    quality: QualityReport | None = None
    provider: str
    model: str
    attempts: int = 1
