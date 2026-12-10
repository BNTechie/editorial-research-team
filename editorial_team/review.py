"""Rule-based reviewer. It stays deterministic in both modes, so it can check
model output instead of trusting it."""

import re

CITATION = re.compile(r"\[(S\d+(?:,\s*S\d+)*)\]\s*$")


def _section(draft: str, heading: str) -> list:
    lines, inside = [], False
    for line in draft.splitlines():
        if line.startswith("## "):
            inside = line == heading
            continue
        if inside and line.startswith("- "):
            lines.append(line)
    return lines


def review_draft(draft: str, evidence: list, incomplete: list) -> list:
    """Return a list of problems. An empty list means the draft passes."""
    problems = []
    evidence_sources = {s for r in evidence for s in r["sources"]}

    # Factual support: every finding cites sources that were validated
    findings = _section(draft, "## Findings")
    cited_anywhere = set()
    for bullet in findings:
        match = CITATION.search(bullet)
        cited = set(re.split(r",\s*", match.group(1))) if match else set()
        cited_anywhere |= cited
        if not cited:
            problems.append(f"unsupported: no citation in '{bullet[2:50]}...'")
        elif not cited <= evidence_sources:
            problems.append(f"unsupported: {sorted(cited - evidence_sources)} not in validated evidence")

    # Completeness: every validated source is used at least once
    unused = evidence_sources - cited_anywhere
    if unused:
        problems.append(f"incomplete: validated sources not cited {sorted(unused)}")

    # Formatting
    if not draft.startswith("# "):
        problems.append("format: missing title")
    if not findings:
        problems.append("format: missing or empty Findings section")
    if "## Sources" not in draft:
        problems.append("format: missing Sources section")
    if incomplete and "## Gaps" not in draft:
        problems.append("format: incomplete work is not reported in a Gaps section")
    return problems
