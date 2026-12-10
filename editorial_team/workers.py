"""Deterministic workers. Same interface as the Claude-backed workers.

Every method returns (output, usage). usage records one call and, for model
workers, the token counts.
"""

from .contracts import MAX_TASKS, Task
from .corpus import retrieve

NO_TOKENS = {"calls": 1, "input_tokens": 0, "output_tokens": 0}


def render_draft(question: str, evidence: list, incomplete: list, corpus: dict) -> str:
    lines = [f"# {question}", "", "## Findings"]
    for result in evidence:
        citation = "[" + ", ".join(result["sources"]) + "]"
        for claim in result["claims"]:
            lines.append(f"- {claim} {citation}")
    if incomplete:
        lines += ["", "## Gaps", f"- Not researched: {', '.join(incomplete)}"]
    cited = sorted({s for r in evidence for s in r["sources"]})
    lines += ["", "## Sources"]
    lines += [
        f"- {sid}: {corpus[sid].title if sid in corpus else 'not in the source notes'}"
        for sid in cited
    ]
    return "\n".join(lines)


class DeterministicWorkers:
    name = "deterministic"

    def __init__(self, corpus: dict):
        self.corpus = corpus

    def plan(self, question: str):
        sources = retrieve(question, self.corpus, k=MAX_TASKS)
        tasks = [
            Task(task_id=f"t{i + 1}", question=f"{question} Focus: {s.title}.")
            for i, s in enumerate(sources)
        ]
        return tasks, NO_TOKENS

    def research(self, task: Task):
        best = retrieve(task["question"], self.corpus, k=1)
        if not best:
            result = {"task_id": task["task_id"], "claims": [], "sources": [], "status": "failed"}
        else:
            source = best[0]
            result = {
                "task_id": task["task_id"],
                "claims": list(source.sentences[:2]),
                "sources": [source.source_id],
                "status": "ok",
            }
        return result, NO_TOKENS

    def write(self, question: str, evidence: list, incomplete: list, problems: list):
        return render_draft(question, evidence, incomplete, self.corpus), NO_TOKENS
