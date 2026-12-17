"""Smoke test for the Streamlit UI using Streamlit's headless AppTest runner."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).parents[1] / "app.py")


def test_generate_with_mock_provider(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    at.sidebar.selectbox[1].select("login_story.md").run()
    assert "REST API user authentication" in at.text_area[0].value
    at.button[0].click().run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert labels == ["Overall", "Coverage", "Specificity", "Gherkin Syntax"]
    assert "Feature: REST API user authentication" in at.code[0].value


def test_invalid_story_shows_error():
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_area[0].input("# Only a title").run()
    at.button[0].click().run()
    assert at.error
    assert "Invalid user story" in at.error[0].value
