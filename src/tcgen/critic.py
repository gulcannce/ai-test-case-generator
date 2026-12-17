"""Quality evaluation of a generated suite.

Two layers, on purpose:

1. Rule-based scoring (deterministic, reproducible): Coverage, Specificity and Gherkin
   Syntax are computed with plain code, and the rendered feature file is parsed by the
   official Cucumber Gherkin parser. An LLM grading its own output is not a reliable
   metric, so the numbers never come from a model.
2. LLM review (optional): the configured provider is asked only for qualitative gaps,
   i.e. missing edge cases and vague steps. Its suggestions are merged with the rule-based
   risk checklist and de-duplicated.
"""

from __future__ import annotations

import re

from gherkin.parser import Parser

from tcgen.exporters import to_feature
from tcgen.llm import BaseLLMClient, LLMError
from tcgen.models import (
    CriterionScore,
    CriticReview,
    Finding,
    GeneratedSuite,
    Keyword,
    QualityReport,
    ScenarioType,
    SuggestedEdgeCase,
    UserStory,
)
from tcgen.prompts import CRITIC_SYSTEM, critic_prompt

WEIGHTS = {"Coverage": 0.4, "Specificity": 0.35, "Gherkin Syntax": 0.25}
EXPECTED_TYPES = (
    ScenarioType.POSITIVE,
    ScenarioType.NEGATIVE,
    ScenarioType.BOUNDARY,
    ScenarioType.SECURITY,
)
MAX_STEPS = 10

VAGUE_PHRASES = re.compile(
    r"\b(valid|invalid|correct(ly)?|proper(ly)?|appropriate(ly)?|successfully|"
    r"works?|as expected|some|etc|an error( message)?( is shown| is displayed)?|"
    r"the (data|details|information)|accordingly|relevant|preconditions?|the flow)\b",
    re.IGNORECASE,
)
# Concrete evidence in an assertion: numbers, quoted values, <placeholders>, HTTP codes.
CONCRETE = re.compile(r"\d|\"[^\"]+\"|'[^']+'|<[^<>]+>")

# (signal in the story, evidence in the suite, suggestion if evidence is missing)
RISK_CHECKLIST: list[tuple[str, str, SuggestedEdgeCase]] = [
    (
        r"\b(pay|payment|checkout|price|amount|total|currency|discount|coupon)\b",
        r"\b(currency|rounding|decimal|0\.01|negative amount)\b",
        SuggestedEdgeCase(
            description="Monetary rounding and currency precision (e.g. 0.005 rounding, 0 and negative totals)",
            rationale="Floating-point and rounding defects cause visible billing errors.",
            suggested_type=ScenarioType.BOUNDARY,
        ),
    ),
    (
        r"\b(pay|payment|checkout|purchase|order|buy)\b",
        r"\b(twice|double|duplicate|idempot\w*|retry)\b",
        SuggestedEdgeCase(
            description="Duplicate submission of a payment or order (double click, client retry)",
            rationale="Without idempotency the customer can be charged twice.",
            suggested_type=ScenarioType.EDGE_CASE,
        ),
    ),
    (
        r"\b(login|log in|sign in|password|authenticat\w*|credential)\b",
        r"\b(lock\w*|brute|attempts|rate.?limit|throttl\w*)\b",
        SuggestedEdgeCase(
            description="Repeated failed sign-in attempts (brute force / credential stuffing)",
            rationale="Unlimited attempts let attackers guess passwords.",
            suggested_type=ScenarioType.SECURITY,
        ),
    ),
    (
        r"\b(token|session|jwt|link|expir\w*)\b",
        r"\b(expired|tamper\w*|revoked|signature|reused?)\b",
        SuggestedEdgeCase(
            description="Expired, revoked, reused or tampered tokens",
            rationale="Token validation gaps are a common authentication bypass.",
            suggested_type=ScenarioType.SECURITY,
        ),
    ),
    (
        r"\b(email|name|username|address|text|input|field|search)\b",
        r"\b(empty|blank|unicode|emoji|max(imum)? length|whitespace|special characters?)\b",
        SuggestedEdgeCase(
            description="Empty, whitespace-only, very long and Unicode/emoji input",
            rationale="Input handling defects surface as crashes, truncation or injection.",
            suggested_type=ScenarioType.EDGE_CASE,
        ),
    ),
    (
        r"\b(minute|hour|day|daily|time|timer|schedule|refill|regenerat\w*)\b",
        r"\b(time ?zone|clock|midnight|dst|daylight|offline)\b",
        SuggestedEdgeCase(
            description="Clock and time-zone changes (device clock moved, DST switch, midnight rollover)",
            rationale="Time-based rules are easy to exploit or break by changing the clock.",
            suggested_type=ScenarioType.EDGE_CASE,
        ),
    ),
    (
        r"\b(purchase|in-app|store|receipt|subscription|refund)\b",
        r"\b(receipt|refund\w*|restore|pending|interrupted|cancel\w*)\b",
        SuggestedEdgeCase(
            description="Interrupted, pending, refunded or restored store purchases",
            rationale="Store transactions complete asynchronously; entitlement can be lost or duplicated.",
            suggested_type=ScenarioType.NEGATIVE,
        ),
    ),
    (
        r"\b(api|endpoint|request|response|http|rest)\b",
        r"\b(4\d\d|5\d\d|timeout|malformed|content-type|payload)\b",
        SuggestedEdgeCase(
            description="Malformed payloads, wrong content type and upstream timeouts",
            rationale="APIs must fail with precise 4xx errors instead of 500s or partial writes.",
            suggested_type=ScenarioType.NEGATIVE,
        ),
    ),
]


def _clamp(value: float) -> int:
    return max(0, min(100, round(value)))


def score_coverage(
    story: UserStory, suite: GeneratedSuite
) -> tuple[CriterionScore, list[str], list[Finding]]:
    covered = {c for s in suite.scenarios for c in s.covers}
    uncovered = [ac for ac in story.ac_ids if ac not in covered]
    ac_ratio = 1 - len(uncovered) / len(story.ac_ids)

    present = {s.type for s in suite.scenarios}
    missing_types = [t.value for t in EXPECTED_TYPES if t not in present]
    type_ratio = 1 - len(missing_types) / len(EXPECTED_TYPES)

    findings = [Finding(criterion="Coverage", message=f"{ac} has no scenario") for ac in uncovered]
    findings += [
        Finding(criterion="Coverage", message=f"no {t} scenario in the suite")
        for t in missing_types
    ]
    score = CriterionScore(
        name="Coverage",
        score=_clamp(100 * (0.7 * ac_ratio + 0.3 * type_ratio)),
        weight=WEIGHTS["Coverage"],
        details=(
            f"{len(story.ac_ids) - len(uncovered)}/{len(story.ac_ids)} acceptance criteria covered; "
            f"{len(EXPECTED_TYPES) - len(missing_types)}/{len(EXPECTED_TYPES)} scenario types present"
        ),
    )
    return score, uncovered, findings


def score_specificity(suite: GeneratedSuite) -> tuple[CriterionScore, list[Finding]]:
    steps = [s for sc in suite.scenarios for s in sc.steps]
    vague = [s.text for s in steps if VAGUE_PHRASES.search(s.text)]

    # An assertion is concrete if a Then (or a step continuing a Then) contains evidence.
    assertions: list[str] = []
    for sc in suite.scenarios:
        in_then = False
        for s in sc.steps:
            if s.keyword == Keyword.THEN:
                in_then = True
            elif s.keyword in (Keyword.GIVEN, Keyword.WHEN):
                in_then = False
            if in_then:
                assertions.append(s.text)
    concrete = [a for a in assertions if CONCRETE.search(a)]

    vague_ratio = len(vague) / len(steps)
    concrete_ratio = len(concrete) / len(assertions) if assertions else 0.0
    findings = [
        Finding(criterion="Specificity", message=f'vague step: "{text}"')
        for text in dict.fromkeys(vague)
    ][:8]
    if concrete_ratio < 0.5:
        findings.append(
            Finding(
                criterion="Specificity",
                message=(
                    f"only {len(concrete)}/{len(assertions)} assertions contain a concrete value "
                    "(number, quoted text, status code or <placeholder>)"
                ),
            )
        )
    score = CriterionScore(
        name="Specificity",
        score=_clamp(100 * (0.5 * (1 - vague_ratio) + 0.5 * concrete_ratio)),
        weight=WEIGHTS["Specificity"],
        details=(
            f"{len(vague)}/{len(steps)} steps use vague wording; "
            f"{len(concrete)}/{len(assertions)} assertions are concrete"
        ),
    )
    return score, findings


def score_gherkin(suite: GeneratedSuite) -> tuple[CriterionScore, list[Finding]]:
    try:
        Parser().parse(to_feature(suite))
    except Exception as exc:  # the parser raises several exception types
        message = str(exc).splitlines()[0]
        return (
            CriterionScore(
                name="Gherkin Syntax",
                score=0,
                weight=WEIGHTS["Gherkin Syntax"],
                details=f"Cucumber parser rejected the feature: {message}",
            ),
            [Finding(criterion="Gherkin Syntax", message=message)],
        )

    findings: list[Finding] = []
    for sc in suite.scenarios:
        kws = [s.keyword for s in sc.steps]
        first_then = kws.index(Keyword.THEN)
        if Keyword.WHEN in kws[first_then:]:
            findings.append(
                Finding(
                    criterion="Gherkin Syntax",
                    message=f'"{sc.name}" has a When after a Then (tests more than one behaviour)',
                )
            )
        if len(kws) > MAX_STEPS:
            findings.append(
                Finding(
                    criterion="Gherkin Syntax",
                    message=f'"{sc.name}" has {len(kws)} steps (> {MAX_STEPS}); consider splitting',
                )
            )
    penalty = 100 * len(findings) / len(suite.scenarios)
    return (
        CriterionScore(
            name="Gherkin Syntax",
            score=_clamp(100 - penalty),
            weight=WEIGHTS["Gherkin Syntax"],
            details=f"parsed by the Cucumber Gherkin parser; {len(findings)} style issue(s)",
        ),
        findings,
    )


def checklist_suggestions(story: UserStory, suite: GeneratedSuite) -> list[SuggestedEdgeCase]:
    story_text = story.to_prompt_markdown()
    suite_text = " ".join(
        [s.name for s in suite.scenarios]
        + [st.text for s in suite.scenarios for st in s.steps]
        + [e.description for e in suite.edge_cases]
    )
    return [
        suggestion
        for signal, evidence, suggestion in RISK_CHECKLIST
        if re.search(signal, story_text, re.IGNORECASE)
        and not re.search(evidence, suite_text, re.IGNORECASE)
    ]


def _dedupe(items: list[SuggestedEdgeCase]) -> list[SuggestedEdgeCase]:
    seen: set[str] = set()
    out = []
    for item in items:
        key = re.sub(r"\W+", " ", item.description.lower()).strip()[:40]
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def evaluate(
    story: UserStory, suite: GeneratedSuite, reviewer: BaseLLMClient | None = None
) -> QualityReport:
    coverage, uncovered, cov_findings = score_coverage(story, suite)
    specificity, spec_findings = score_specificity(suite)
    gherkin, gh_findings = score_gherkin(suite)
    criteria = [coverage, specificity, gherkin]
    overall = _clamp(sum(c.score * c.weight for c in criteria) / sum(c.weight for c in criteria))

    suggestions = checklist_suggestions(story, suite)
    summary = ""
    findings = cov_findings + spec_findings + gh_findings
    if reviewer is not None:
        try:
            review = reviewer.generate_structured(
                system=CRITIC_SYSTEM, prompt=critic_prompt(story, suite), schema=CriticReview
            )
        except LLMError as exc:
            summary = f"LLM review skipped: {exc}"
        else:
            suggestions = review.missing_edge_cases + suggestions
            summary = review.summary
            findings += [
                Finding(criterion="Specificity", message=f'reviewer flagged vague step: "{v}"')
                for v in review.vague_steps
            ]

    return QualityReport(
        overall=overall,
        criteria=criteria,
        findings=findings,
        uncovered_criteria=uncovered,
        missing_edge_cases=_dedupe(suggestions),
        reviewer_summary=summary,
    )
