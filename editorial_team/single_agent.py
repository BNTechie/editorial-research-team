"""Single-agent baseline: one call answers the whole question.

It uses the same source notes and is judged by the same reviewer as the
team, so the two can be compared on the same questions.
"""

from .claude_workers import Findings, _usage
from .corpus import retrieve
from .contracts import MAX_TASKS
from .review import review_draft
from .workers import render_draft


def single_agent_answer(question: str, corpus: dict, model=None) -> dict:
    sources = retrieve(question, corpus, k=MAX_TASKS)
    evidence = [{"claims": list(s.sentences[:2]), "sources": [s.source_id]} for s in sources]

    if model is None:
        draft = render_draft(question, evidence, [], corpus)
        usage = {"calls": 1, "input_tokens": 0, "output_tokens": 0}
    else:
        notes = "\n\n".join(f"[{s.source_id}] {s.title}\n{s.text}" for s in sources)
        structured = model.with_structured_output(Findings, include_raw=True)
        reply = structured.invoke([
            ("system", "Answer only from the notes. Every finding must list the source IDs "
                       "that support it, and every note must be cited at least once."),
            ("human", f"Question: {question}\n\nNotes:\n{notes}"),
        ])
        findings = reply["parsed"]
        rows = [{"claims": [f.text], "sources": f.sources} for f in (findings.items if findings else [])]
        draft = render_draft(question, rows, [], corpus)
        usage = _usage(reply["raw"])

    problems = review_draft(draft, evidence, [])
    return {"draft": draft, "passed": not problems, "problems": problems, **usage}
