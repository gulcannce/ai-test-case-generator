"""Pipeline: story -> LLM -> validated suite (with retry on validation errors) -> critic."""

from __future__ import annotations

from pydantic import ValidationError

from tcgen.critic import evaluate
from tcgen.llm import BaseLLMClient, LLMError
from tcgen.models import GeneratedSuite, GenerationResult, UserStory
from tcgen.prompts import GENERATOR_SYSTEM, generator_prompt

DEFAULT_MAX_ATTEMPTS = 3


class GenerationError(RuntimeError):
    pass


def generate_suite(
    story: UserStory, client: BaseLLMClient, max_attempts: int = DEFAULT_MAX_ATTEMPTS
) -> tuple[GeneratedSuite, int]:
    """Ask the model for a suite; when validation fails, retry with the errors as feedback."""
    feedback: str | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            suite = client.generate_structured(
                system=GENERATOR_SYSTEM,
                prompt=generator_prompt(story, feedback),
                schema=GeneratedSuite,
            )
        except (LLMError, ValidationError) as exc:
            feedback = str(exc)
        else:
            problems = suite.check_against(story)
            if not problems:
                return suite, attempt
            feedback = "\n".join(f"- {p}" for p in problems)
    raise GenerationError(
        f"No valid suite after {max_attempts} attempt(s). Last problems:\n{feedback}"
    )


def run(
    story: UserStory,
    client: BaseLLMClient,
    *,
    evaluate_quality: bool = True,
    llm_review: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> GenerationResult:
    suite, attempts = generate_suite(story, client, max_attempts)
    quality = evaluate(story, suite, client if llm_review else None) if evaluate_quality else None
    return GenerationResult(
        story=story,
        suite=suite,
        quality=quality,
        provider=client.provider,
        model=client.model,
        attempts=attempts,
    )
