"""Splits a trial's eligibility text into who can join and who can't.

Researchers type this text freely. Most use the headings "Inclusion Criteria" and "Exclusion
Criteria", some repeat them for several groups of people, and a few use none. Every line is kept:
text without a known heading becomes "other", so a reader can judge it.
"""

import re
from typing import Literal

from pydantic import BaseModel

from app.integrations.ctgov_client import unescape

Kind = Literal["inclusion", "exclusion", "other"]

BULLET = re.compile(r"(?:[*•-]|\d+[.)])\s+")
STANDARD_HEADING = re.compile(r"(?:key |main |major )?(?:in|ex)clusion criteria\s*:?", re.I)
HEADING_WITH_RULE = re.compile(r"((?:in|ex)clusion criteria)\s*:\s*(\S.*)", re.I)


class Rule(BaseModel):
    text: str
    level: int  # 0 for a main rule, 1 or more for the points under it


class RuleGroup(BaseModel):
    kind: Kind
    heading: str
    rules: list[Rule]


def _heading_kind(line: str) -> Kind | None:
    """The kind of rules that a heading like "Key Inclusion Criteria" announces."""
    text = line.lower().rstrip(" :")
    if len(line) > 150 or line.endswith("."):
        return None
    if re.search(r"inclusion\s*(?:/|and|or|&)?\s*exclusion", text):
        return None  # about both, such as "Other inclusion/exclusion criteria may apply"
    included, excluded = "inclusion criteria" in text, "exclusion criteria" in text
    is_heading = (
        line.endswith(":")
        or text.endswith("criteria")
        or text.startswith(("inclusion criteria", "exclusion criteria"))
    )
    if included == excluded or not is_heading:
        return None
    return "inclusion" if included else "exclusion"


def _sentence_kind(line: str) -> Kind | None:
    """The same for a sentence, such as "Patients who meet any of these are excluded:"."""
    text = line.lower()
    if len(line) > 150 or not line.endswith(":"):
        return None
    if re.search(r"\b(?:not (?:be )?eligible|ineligible|excluded)\b", text):
        return "exclusion"
    # Only at the start. "Patients with X may be eligible if:" is an exception to a rule
    # above it, often an exclusion rule, and must not turn what follows into inclusion rules.
    if re.match(r"(?:for this study, )?eligible\b", text):
        return "inclusion"
    return None


def split_eligibility(text: str) -> list[RuleGroup]:
    groups: list[RuleGroup] = []

    def start(kind: Kind, heading: str) -> None:
        groups.append(RuleGroup(kind=kind, heading=heading.rstrip(" :"), rules=[]))

    def add(rule: str, level: int) -> None:
        if not groups:
            start("other", "Details")
        groups[-1].rules.append(Rule(text=rule, level=level))

    for raw_line in unescape(text).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        bullet = BULLET.match(line)
        content = line[bullet.end() :] if bullet else line.lstrip("* ") or line

        if match := HEADING_WITH_RULE.fullmatch(content):
            heading, rule = match.groups()
            start("inclusion" if heading.lower().startswith("in") else "exclusion", heading)
            add(rule, 0)
        elif bullet and not STANDARD_HEADING.fullmatch(content):
            # Numbers stay, because rules refer to each other by number.
            level = (len(raw_line) - len(raw_line.lstrip())) // 2
            add(line if line[0].isdigit() else content, min(level, 3))
        elif kind := _heading_kind(content):
            start(kind, content)
        elif (kind := _sentence_kind(content)) and not (
            # Right under "Exclusion Criteria", such a sentence only introduces the list.
            groups and groups[-1].kind == kind and not groups[-1].rules
        ):
            start(kind, content)
        else:
            add(content, 0)

    # Some texts repeat a heading. Drop the empty one, but keep a heading that has no list at all.
    return [
        group
        for group, following in zip(groups, [*groups, None][1:], strict=True)
        if group.rules or following is None or following.kind != group.kind
    ]
