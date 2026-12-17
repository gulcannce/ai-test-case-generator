"""Parse a Markdown user story file into a `UserStory`.

Expected shape (headings are case-insensitive, extra sections are kept as notes):

    # Password reset
    As a registered user
    I want to reset my password
    So that I can regain access to my account

    ## Acceptance Criteria
    - A reset link is emailed within 1 minute
    - The link expires after 30 minutes

Plain-text stories work too: the first line becomes the title when there is no
'# ' heading, and an 'Acceptance Criteria:' line without '#' starts the criteria list.

Acceptance criteria get deterministic IDs (AC-1, AC-2, ...) so coverage can be checked.
"""

from __future__ import annotations

import re
from pathlib import Path

from tcgen.models import AcceptanceCriterion, UserStory

_AC_HEADING = re.compile(r"^(?:#{1,6}\s*)?acceptance criteria\s*:?\s*$", re.IGNORECASE)
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*\S)\s*$")


class StoryParseError(ValueError):
    pass


def parse_story(text: str) -> UserStory:
    title = ""
    plain_title = ""
    narrative: list[str] = []
    criteria: list[str] = []
    notes: list[str] = []
    section = "narrative"

    for raw in text.splitlines():
        line = raw.rstrip()
        if _AC_HEADING.match(line):
            section = "ac"
            continue
        heading = _HEADING.match(line)
        if heading:
            if not title and heading.group(1) == "#":
                title = heading.group(2).strip()
                section = "narrative"
            else:
                section = "notes"
                notes.append(line)
            continue
        if section == "narrative":
            if line.strip():
                narrative.append(line.strip())
        elif section == "ac" and not line.strip():
            continue
        elif section == "ac":
            bullet = _BULLET.match(line)
            if bullet:
                criteria.append(bullet.group(1))
            elif line.strip() and criteria:
                # continuation line of the previous bullet
                criteria[-1] = f"{criteria[-1]} {line.strip()}"
        else:
            notes.append(line)

    if not title and len(narrative) > 1 and not _is_narrative_line(narrative[0]):
        plain_title = narrative.pop(0)
    if not narrative:
        raise StoryParseError("User story has no narrative (expected 'As a ... I want ...').")
    if not criteria:
        raise StoryParseError(
            "No acceptance criteria found. Add an '## Acceptance Criteria' section with bullets."
        )

    return UserStory(
        title=title or plain_title or "Untitled story",
        narrative="\n".join(narrative),
        acceptance_criteria=[
            AcceptanceCriterion(id=f"AC-{i}", text=c) for i, c in enumerate(criteria, 1)
        ],
        notes="\n".join(notes).strip(),
    )


def _is_narrative_line(line: str) -> bool:
    return line.lower().startswith(("as a ", "as an ", "i want", "so that"))


def load_story(path: Path) -> UserStory:
    return parse_story(path.read_text(encoding="utf-8"))
