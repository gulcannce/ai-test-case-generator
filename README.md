# AI Test Case Generator

[![CI](https://github.com/gulcannce/ai-test-case-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/gulcannce/ai-test-case-generator/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Turn a user story into a **validated BDD test suite**: positive, negative, boundary,
edge-case and security scenarios in Gherkin, plus edge-case risks, a Definition of Done,
open questions for the team and a **reproducible quality score**.

It is built the way a QA engineer would want an AI tool to behave:

- **The model never writes free text that you have to trust.** It returns a structured
  object that Pydantic validates, including Gherkin rules (Given/When/Then order, at least
  one assertion, placeholders that match the Examples table, real acceptance-criterion
  IDs). Invalid output is sent back to the model with the exact errors and retried.
- **The quality score is computed by code, not by the model.** Coverage, Specificity and
  Gherkin Syntax are measured deterministically, and every rendered `.feature` file is
  parsed by the official Cucumber Gherkin parser. The LLM is only asked for qualitative
  gaps (missing edge cases), which are merged with a rule-based risk checklist.
- **It runs with no API key.** A deterministic `--mock` provider makes the whole pipeline,
  the test suite and CI work offline, and the same code switches to Claude or OpenAI with
  one environment variable.

```console
$ tcgen generate --input examples/login_story.md --mock --format feature
Feature: REST API user authentication
  As an API client of the account service
  I want to exchange a user's email and password for an access token
  So that I can call protected endpoints on the user's behalf

  @positive @high @AC-1
  Scenario: AC-1 — POST /auth/login with a registered email and correct passwo…
    Given the preconditions for AC-1 are met
    When the user completes the flow described in AC-1
    Then POST /auth/login with a registered email and correct password returns 200 and a JWT access token
  ...
Quality 72/100 (Coverage 92, Specificity 30, Gherkin Syntax 100) · 15 scenarios · 2 suggested edge case(s) · mock/rule-based-v1
```

> The output above comes from the offline mock, which is a rule-based template engine, not
> a language model. Its generic steps are exactly what the critic is designed to catch: note
> the low Specificity score and the missing boundary scenario that pulls Coverage below 100.

## Contents

- [Architecture](#architecture)
- [Quick start (no API key)](#quick-start-no-api-key)
- [Using Claude or OpenAI](#using-claude-or-openai)
- [CLI reference](#cli-reference)
- [Web UI](#web-ui)
- [Input format](#input-format)
- [Quality scoring](#quality-scoring)
- [Examples](#examples)
- [Testing](#testing)
- [Project layout](#project-layout)
- [Limitations and roadmap](#limitations-and-roadmap)

## Architecture

```mermaid
flowchart LR
    A[User story<br/>.md / .txt / text] --> B[story.py<br/>parser]
    B -->|UserStory<br/>AC-1..n| C[generator.py]
    C -->|system + prompt<br/>+ Pydantic schema| D{{BaseLLMClient}}
    D --- D1[AnthropicClient]
    D --- D2[OpenAIClient]
    D --- D3[MockLLMClient<br/>offline, deterministic]
    D -->|GeneratedSuite| E[Pydantic validation<br/>+ AC reference check]
    E -->|errors as feedback<br/>max 3 attempts| C
    E -->|valid suite| F[critic.py]
    F --> F1[Rule-based scores<br/>Coverage · Specificity · Gherkin]
    F --> F2[Cucumber Gherkin parser]
    F --> F3[LLM review<br/>missing edge cases]
    F -->|QualityReport| G[exporters.py]
    G --> H1[.feature]
    G --> H2[.json]
    G --> H3[.md report]
```

| Module | Responsibility |
|---|---|
| `models.py` | Pydantic models for the story, suite and quality report; Gherkin structure validators |
| `story.py` | Parses Markdown or plain-text stories and assigns stable IDs (`AC-1`, `AC-2`, …) |
| `prompts.py` | Generator and critic prompts; inputs are wrapped in tags and treated as data |
| `llm/` | `BaseLLMClient` interface, provider implementations and the `get_client()` factory |
| `generator.py` | Generation loop with validation feedback and retries |
| `critic.py` | Deterministic scoring, risk checklist, optional LLM review |
| `exporters.py` | Renders Gherkin, JSON and the Markdown test report |
| `cli.py` / `app.py` | Typer CLI and Streamlit UI |

### Design decisions

| Decision | Why |
|---|---|
| Structured output instead of asking for Gherkin text | Free-form Gherkin from a model can be syntactically broken or skip criteria. A schema makes coverage checkable and rendering deterministic. |
| Validation rules in Pydantic validators, not JSON-schema constraints | Keeps the schema portable across providers, and each violation becomes a precise message that is fed back on retry. |
| Numeric scores from code, LLM only for suggestions | An LLM grading its own output is not a stable metric. The same suite always gets the same score, so scores can gate CI (`--min-score`). |
| Mock provider as the default | Anyone can clone and run the project in one command; tests and CI need no secrets. |
| Anthropic via `messages.parse`, OpenAI via JSON mode + local validation | Claude's structured outputs accept the Pydantic schema directly. OpenAI's strict mode rejects optional fields with defaults, so the schema is sent in the prompt and validated locally. |

## Quick start (no API key)

Requires Python 3.10+.

```bash
git clone https://github.com/gulcannce/ai-test-case-generator.git
cd ai-test-case-generator
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

tcgen generate --input examples/login_story.md --mock --format all --out build/
```

This writes `build/login_story.feature`, `build/login_story.json` and `build/login_story.md`.
`python -m tcgen generate ...` works the same way as the `tcgen` command.

## Using Claude or OpenAI

```bash
pip install -e ".[anthropic]"     # or ".[openai]", or ".[all]" for both plus the web UI
cp .env.example .env              # then fill in the provider and key
```

`.env.example`:

```dotenv
LLM_PROVIDER=mock            # mock | anthropic | openai
ANTHROPIC_API_KEY=
# ANTHROPIC_MODEL=claude-opus-5-5
OPENAI_API_KEY=
# OPENAI_MODEL=gpt-4.1
```

```bash
LLM_PROVIDER=anthropic tcgen generate --input examples/checkout_story.md
tcgen generate --input examples/checkout_story.md --provider openai --model gpt-4.1
```

The provider is chosen by `--mock`, then `--provider`, then `LLM_PROVIDER`, and falls back
to `mock`. The Anthropic client also picks up credentials from `ant auth login` when no
`ANTHROPIC_API_KEY` is set. Adding a provider means implementing one method:

```python
class BaseLLMClient(ABC):
    def generate_structured(self, *, system: str, prompt: str, schema: type[T]) -> T: ...
```

## CLI reference

```text
tcgen generate [--input FILE | --text STORY] [OPTIONS]

  -i, --input FILE          User story file (Markdown or plain text)
  -t, --text TEXT           User story text instead of a file
  -f, --format FORMAT       feature | json | md | all            [default: feature]
  -o, --out DIR             Write files instead of printing to stdout
  -p, --provider NAME       mock | anthropic | openai            [default: $LLM_PROVIDER or mock]
  -m, --model NAME          Override the provider's default model
      --mock                Use the offline deterministic provider
      --critic/--no-critic  Score the suite                      [default: on]
      --llm-review/--no-llm-review
                            Ask the model for missing edge cases [default: on]
      --min-score N         Exit with code 3 when the quality score is below N
```

| Exit code | Meaning |
|---|---|
| 0 | Success |
| 1 | Provider error or no valid suite after retries |
| 2 | Invalid arguments or invalid user story |
| 3 | Quality score below `--min-score` |

Generated content goes to stdout and status messages go to stderr, so output can be piped:
`tcgen generate -i story.md --mock -f json | jq '.quality.overall'`.

## Web UI

```bash
pip install -e ".[web]"
streamlit run app.py
```

Paste a story or load one of the examples, pick a provider, and generate. The UI shows the
overall and per-criterion scores, the feature file, findings, suggested edge cases, the
Definition of Done checklist and open questions, with download buttons for `.feature`,
`.json` and `.md`.

## Input format

```markdown
# Password reset
As a registered user
I want to reset my password
So that I can regain access to my account

## Acceptance Criteria
- A reset link is emailed within 1 minute
- The new password must be at least 12 characters

## Notes
Anything else is kept as context for the model.
```

Plain text works too: without a `# ` heading the first line becomes the title, and an
`Acceptance Criteria:` line starts the list. Numbered (`1.`, `2)`) and checkbox
(`- [ ]`) bullets are accepted, and wrapped lines are joined to the previous criterion.

## Quality scoring

| Criterion | Weight | How it is measured |
|---|---:|---|
| Coverage | 40% | 70% share of acceptance criteria with at least one scenario, 30% share of the expected scenario types (positive, negative, boundary, security) present |
| Specificity | 35% | 50% share of steps without vague wording ("valid", "correctly", "an error is shown", …), 50% share of assertions (`Then` and its `And`/`But` steps) that contain a concrete value: number, quoted text, status code or `<placeholder>` |
| Gherkin Syntax | 25% | 0 if the Cucumber Gherkin parser rejects the rendered file; otherwise 100 minus a penalty per scenario that has a `When` after a `Then` or more than 10 steps |

Structural rules (a scenario starts with Given or When, contains a When and a Then, never
starts with And/But, uses only placeholders that exist in its Examples table, and so on)
are enforced earlier by validation, so a suite that reaches the critic is already
well-formed. The critic then adds **suggested edge cases** from two sources: a risk
checklist that fires when the story mentions a risky domain (payments, credentials,
tokens, free-text input, time, store purchases, APIs) and the suite shows no evidence of
testing it, and the provider's own review when `--llm-review` is on.

## Examples

Three stories from different domains, each with committed output generated by the
offline mock (`make examples` regenerates them):

| Story | Domain | Output |
|---|---|---|
| [`checkout_story.md`](examples/checkout_story.md) | E-commerce cart and card payment | [`.feature`](examples/output/checkout_story.feature) · [`.md`](examples/output/checkout_story.md) · [`.json`](examples/output/checkout_story.json) |
| [`energy_iap_story.md`](examples/energy_iap_story.md) | Mobile game energy system and in-app purchase | [`.feature`](examples/output/energy_iap_story.feature) · [`.md`](examples/output/energy_iap_story.md) · [`.json`](examples/output/energy_iap_story.json) |
| [`login_story.md`](examples/login_story.md) | REST API authentication (JWT, lockout, refresh) | [`.feature`](examples/output/login_story.feature) · [`.md`](examples/output/login_story.md) · [`.json`](examples/output/login_story.json) |

These files double as golden files: `tests/test_examples.py` fails if the generator's
output drifts from them.

## Testing

```bash
pytest                                   # 96 tests, no API key or network needed
pytest --cov=tcgen --cov-report=term-missing
ruff check . && ruff format --check .
ANTHROPIC_API_KEY=... pytest -m live     # optional: real provider round trip
```

| Area | What is covered |
|---|---|
| Schema (`test_models.py`) | Gherkin structure rules, keyword enum, placeholder/Examples consistency, ragged tables, duplicate names, dangling references |
| Parser (`test_story.py`) | Markdown and plain text, numbered and checkbox bullets, continuation lines, error cases |
| Providers (`test_llm.py`) | Factory and env precedence, mock determinism and boundary logic, Anthropic and OpenAI clients against SDK fakes (refusal, truncation, schema violations), schema accepted by the Anthropic SDK transform |
| Generator (`test_generator.py`) | Retry with validation feedback, provider errors, giving up after N attempts |
| Critic (`test_critic.py`) | Score formulas, uncovered criteria, vague vs concrete steps, parser failure, checklist, LLM review merge and failure |
| Exporters (`test_exporters.py`) | Output parsed by the Cucumber parser, tags, outlines, cell escaping, JSON round trip, Markdown report |
| CLI (`test_cli.py`) | Every exit code, stdout/stderr split, file output, env provider, `--min-score` gate |
| UI (`test_app.py`) | Streamlit app driven headlessly with `AppTest` |
| Regression (`test_examples.py`) | Golden files for all three examples in all three formats |

CI (`.github/workflows/ci.yml`) runs ruff and the test suite on Python 3.10 to 3.13 for
every push and pull request, then runs the CLI end to end with `--min-score`.

## Project layout

```text
├── app.py                    Streamlit UI
├── examples/                 Three user stories and their generated output
├── src/tcgen/
│   ├── cli.py                Typer CLI (`tcgen`)
│   ├── critic.py             Quality scoring and edge-case suggestions
│   ├── exporters.py          .feature / .json / .md rendering
│   ├── generator.py          Generate → validate → retry loop
│   ├── models.py             Pydantic models and validators
│   ├── prompts.py            Prompt templates
│   ├── story.py              User story parser
│   └── llm/                  BaseLLMClient, Anthropic, OpenAI, Mock, factory
└── tests/                    pytest suite (offline)
```

## Limitations and roadmap

- The mock provider demonstrates the pipeline, not generation quality. Its scenarios are
  templates built from the acceptance criteria.
- Specificity is a lexical heuristic. It catches common vague phrasing but cannot judge
  whether a concrete value is the right one.
- One story per run. Batch mode over a folder of stories is the natural next step.
- Planned: step-definition skeletons (pytest-bdd / Cucumber-JS), Jira/Xray import, and a
  small evaluation set to compare providers and prompt versions on the same stories.

## License

[MIT](LICENSE)
