from __future__ import annotations

import json
import re

import pytest
from typer.testing import CliRunner

from tcgen.cli import app
from tests.conftest import STORY_MD

runner = CliRunner()


def _plain(text: str) -> str:
    """Strip ANSI codes and Rich box drawing, collapse wrapping (CI renders usage errors in color)."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    text = re.sub(r"[│╭╮╰╯─]", " ", text)
    return " ".join(text.split())


@pytest.fixture
def story_file(tmp_path):
    path = tmp_path / "reset.md"
    path.write_text(STORY_MD, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _no_provider_env(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)


def test_generate_feature_to_stdout(story_file):
    res = runner.invoke(app, ["generate", "--input", str(story_file), "--mock"])
    assert res.exit_code == 0, res.output
    assert res.stdout.startswith("Feature: Password reset")
    assert "Quality " in res.stderr


def test_generate_json(story_file):
    res = runner.invoke(app, ["generate", "-i", str(story_file), "--mock", "-f", "json"])
    assert res.exit_code == 0
    assert json.loads(res.stdout)["provider"] == "mock"


def test_generate_all_formats_to_directory(story_file, tmp_path):
    out = tmp_path / "out"
    res = runner.invoke(
        app, ["generate", "-i", str(story_file), "--mock", "-f", "all", "-o", str(out)]
    )
    assert res.exit_code == 0, res.output
    assert sorted(p.name for p in out.iterdir()) == ["reset.feature", "reset.json", "reset.md"]


def test_generate_from_text():
    res = runner.invoke(app, ["generate", "--text", STORY_MD, "--mock"])
    assert res.exit_code == 0
    assert "Scenario" in res.stdout


@pytest.mark.parametrize("args", [[], ["--input", "x.md", "--text", "y"]])
def test_requires_exactly_one_input(args, tmp_path):
    if "--input" in args:
        (tmp_path / "x.md").write_text(STORY_MD)
        args = ["--input", str(tmp_path / "x.md"), "--text", "y"]
    res = runner.invoke(app, ["generate", "--mock", *args])
    assert res.exit_code == 2
    assert "exactly one of --input or --text" in _plain(res.output)


def test_missing_file():
    res = runner.invoke(app, ["generate", "--input", "does-not-exist.md", "--mock"])
    assert res.exit_code == 2


def test_invalid_story_exit_code():
    res = runner.invoke(app, ["generate", "--text", "# Title only", "--mock"])
    assert res.exit_code == 2
    assert "Invalid user story" in res.stderr


def test_unknown_provider_exit_code(story_file, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    res = runner.invoke(app, ["generate", "-i", str(story_file)])
    assert res.exit_code == 1
    assert "Unknown LLM_PROVIDER" in res.stderr


def test_provider_env_var_is_used(story_file, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = runner.invoke(app, ["generate", "-i", str(story_file)])
    assert res.exit_code == 0
    assert "mock/rule-based-v1" in res.stderr


def test_min_score_gate(story_file):
    res = runner.invoke(app, ["generate", "-i", str(story_file), "--mock", "--min-score", "100"])
    assert res.exit_code == 3
    assert "below --min-score 100" in res.stderr
    ok = runner.invoke(app, ["generate", "-i", str(story_file), "--mock", "--min-score", "10"])
    assert ok.exit_code == 0


def test_no_critic_skips_scoring(story_file):
    res = runner.invoke(app, ["generate", "-i", str(story_file), "--mock", "--no-critic"])
    assert res.exit_code == 0
    assert "Quality" not in res.stderr


def test_version():
    from tcgen import __version__

    res = runner.invoke(app, ["--version"])
    assert res.exit_code == 0
    assert res.stdout.strip() == __version__
