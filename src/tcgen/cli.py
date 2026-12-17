"""Command-line interface.

tcgen generate --input examples/login_story.md --format feature
tcgen generate --text "As a shopper ..." --format all --out build/
python -m tcgen.cli generate --input story.md --mock
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path

import typer
from dotenv import load_dotenv

from tcgen import __version__
from tcgen.exporters import FORMATS, render, write_outputs
from tcgen.generator import GenerationError, run
from tcgen.llm import PROVIDERS, LLMError, get_client
from tcgen.story import StoryParseError, load_story, parse_story

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Turn user stories into validated Gherkin test scenarios, edge cases and a quality report.",
)


class OutputFormat(str, Enum):
    feature = "feature"
    json = "json"
    md = "md"
    all = "all"


def _version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main_callback(
    version: bool = typer.Option(False, "--version", callback=_version, is_eager=True),
) -> None:
    load_dotenv()


@app.command()
def generate(
    input: Path | None = typer.Option(
        None,
        "--input",
        "-i",
        exists=True,
        dir_okay=False,
        readable=True,
        help="User story file (Markdown or plain text).",
    ),
    text: str | None = typer.Option(
        None, "--text", "-t", help="User story text instead of a file."
    ),
    fmt: OutputFormat = typer.Option(OutputFormat.feature, "--format", "-f", help="Output format."),
    out: Path | None = typer.Option(
        None,
        "--out",
        "-o",
        file_okay=False,
        help="Write files to this directory instead of printing to stdout.",
    ),
    provider: str | None = typer.Option(
        None,
        "--provider",
        "-p",
        help=f"One of {', '.join(PROVIDERS)}. Default: $LLM_PROVIDER or mock.",
    ),
    model: str | None = typer.Option(None, "--model", "-m", help="Override the provider's model."),
    mock: bool = typer.Option(False, "--mock", help="Use the deterministic offline provider."),
    critic: bool = typer.Option(True, "--critic/--no-critic", help="Score the suite."),
    llm_review: bool = typer.Option(
        True, "--llm-review/--no-llm-review", help="Ask the model for missing edge cases."
    ),
    min_score: int | None = typer.Option(
        None,
        "--min-score",
        min=0,
        max=100,
        help="Exit with code 3 when the quality score is below this (useful as a CI gate).",
    ),
) -> None:
    """Generate test scenarios for one user story."""
    if (input is None) == (text is None):
        raise typer.BadParameter("Provide exactly one of --input or --text.")
    try:
        story = load_story(input) if input else parse_story(text or "")
        client = get_client("mock" if mock else provider, model)
        result = run(story, client, evaluate_quality=critic, llm_review=llm_review)
    except StoryParseError as exc:
        typer.secho(f"Invalid user story: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc
    except (LLMError, GenerationError) as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from exc

    formats = list(FORMATS) if fmt == OutputFormat.all else [fmt.value]
    if out:
        stem = input.stem if input else "story"
        for path in write_outputs(result, out, stem, formats):
            typer.echo(f"wrote {path}", err=True)
    else:
        for f in formats:
            typer.echo(render(result, f), nl=False)

    if result.quality:
        q = result.quality
        parts = ", ".join(f"{c.name} {c.score}" for c in q.criteria)
        typer.secho(
            f"Quality {q.overall}/100 ({parts}) · {len(result.suite.scenarios)} scenarios · "
            f"{len(q.missing_edge_cases)} suggested edge case(s) · {client.provider}/{client.model}",
            fg=typer.colors.GREEN if q.overall >= 70 else typer.colors.YELLOW,
            err=True,
        )
        if min_score is not None and q.overall < min_score:
            typer.secho(
                f"Quality {q.overall} is below --min-score {min_score}",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(3)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
