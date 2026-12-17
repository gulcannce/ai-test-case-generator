"""Streamlit UI: paste a user story, review scenarios and quality scores, download outputs.

pip install -e ".[web]"
streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from tcgen.exporters import FORMATS, render
from tcgen.generator import GenerationError, run
from tcgen.llm import PROVIDERS, LLMError, get_client
from tcgen.story import StoryParseError, parse_story

load_dotenv()
EXAMPLES = Path(__file__).parent / "examples"
MIME = {"feature": "text/plain", "json": "application/json", "md": "text/markdown"}

st.set_page_config(page_title="AI Test Case Generator", layout="wide")
st.title("AI Test Case Generator")
st.caption("User story → validated Gherkin scenarios, edge cases and a quality score.")

with st.sidebar:
    provider = st.selectbox("Provider", PROVIDERS, index=0, help="mock needs no API key")
    model = st.text_input("Model override", value="", placeholder="provider default")
    llm_review = st.checkbox("LLM review for missing edge cases", value=True)
    examples = sorted(p.name for p in EXAMPLES.glob("*.md"))
    example = st.selectbox("Load an example", ["—", *examples])

default = (EXAMPLES / example).read_text(encoding="utf-8") if example != "—" else ""
story_text = st.text_area("User story (Markdown)", value=default, height=260)

if st.button("Generate", type="primary", disabled=not story_text.strip()):
    try:
        story = parse_story(story_text)
        with st.spinner("Generating…"):
            result = run(story, get_client(provider, model or None), llm_review=llm_review)
    except StoryParseError as exc:
        st.error(f"Invalid user story: {exc}")
        st.stop()
    except (LLMError, GenerationError) as exc:
        st.error(str(exc))
        st.stop()
    st.session_state["result"] = result

result = st.session_state.get("result")
if result:
    q = result.quality
    cols = st.columns(4)
    cols[0].metric("Overall", f"{q.overall}/100")
    for col, crit in zip(cols[1:], q.criteria, strict=True):
        col.metric(crit.name, crit.score, help=crit.details)

    if q.uncovered_criteria:
        st.warning("Uncovered acceptance criteria: " + ", ".join(q.uncovered_criteria))

    tab_feature, tab_findings, tab_edges, tab_json = st.tabs(
        ["Feature file", "Findings", "Edge cases & DoD", "JSON"]
    )
    with tab_feature:
        st.code(render(result, "feature"), language="gherkin")
    with tab_findings:
        for f in q.findings or []:
            st.write(f"**{f.criterion}** — {f.message}")
        if not q.findings:
            st.success("No findings.")
        if q.reviewer_summary:
            st.info(q.reviewer_summary)
    with tab_edges:
        st.subheader("Suggested additional edge cases")
        for m in q.missing_edge_cases:
            st.write(f"- *({m.suggested_type.value})* {m.description} — {m.rationale}")
        st.subheader("Edge cases in the suite")
        st.table([e.model_dump() for e in result.suite.edge_cases])
        st.subheader("Definition of Done")
        for d in result.suite.definition_of_done:
            st.checkbox(d, value=False, key=f"dod-{d}")
        if result.suite.open_questions:
            st.subheader("Open questions")
            for question in result.suite.open_questions:
                st.write(f"- {question}")
    with tab_json:
        st.json(result.model_dump(mode="json"), expanded=False)

    dl = st.columns(len(FORMATS))
    for col, fmt in zip(dl, FORMATS, strict=True):
        col.download_button(
            f"Download .{fmt}",
            data=render(result, fmt),
            file_name=f"test-suite.{fmt}",
            mime=MIME[fmt],
        )
