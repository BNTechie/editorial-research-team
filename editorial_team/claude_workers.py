"""Claude-backed workers with the same interface as DeterministicWorkers.

The graph, the reviewer and the tests do not change when these are used.
Each worker asks for structured output, so the model's answer is parsed into
a fixed shape before it reaches the graph.
"""

import os

from pydantic import BaseModel, Field

from .contracts import MAX_TASKS, Task
from .corpus import retrieve
from .workers import render_draft

DEFAULT_MODEL = os.environ.get("EDITORIAL_MODEL", "claude-haiku-4-5-20251001")


class Plan(BaseModel):
    subquestions: list[str] = Field(description="Focused research questions, most important first")


class Claim(BaseModel):
    text: str = Field(description="One factual statement supported by the cited source")
    source_id: str = Field(description="ID of the source that supports the statement, e.g. S2")


class Research(BaseModel):
    claims: list[Claim]


class Finding(BaseModel):
    text: str
    sources: list[str] = Field(description="Source IDs that support this finding")


class Findings(BaseModel):
    items: list[Finding]


def _usage(raw) -> dict:
    meta = getattr(raw, "usage_metadata", None) or {}
    return {
        "calls": 1,
        "input_tokens": meta.get("input_tokens", 0),
        "output_tokens": meta.get("output_tokens", 0),
    }


class ClaudeWorkers:
    name = "claude"

    def __init__(self, corpus: dict, model=None):
        if model is None:
            from langchain_anthropic import ChatAnthropic
            model = ChatAnthropic(model=DEFAULT_MODEL, temperature=0)
        self.model = model
        self.corpus = corpus

    def _ask(self, schema, system: str, user: str):
        structured = self.model.with_structured_output(schema, include_raw=True)
        reply = structured.invoke([("system", system), ("human", user)])
        return reply["parsed"], _usage(reply["raw"])

    def plan(self, question: str):
        plan, usage = self._ask(
            Plan,
            f"Split the question into at most {MAX_TASKS} focused research questions. "
            "Do not answer them.",
            question,
        )
        subquestions = [q for q in (plan.subquestions if plan else []) if q.strip()]
        subquestions = subquestions[:MAX_TASKS] or [question]
        tasks = [Task(task_id=f"t{i + 1}", question=q) for i, q in enumerate(subquestions)]
        return tasks, usage

    def research(self, task: Task):
        sources = retrieve(task["question"], self.corpus, k=2)
        if not sources:
            empty = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
            return {"task_id": task["task_id"], "claims": [], "sources": [], "status": "failed"}, empty
        notes = "\n\n".join(f"[{s.source_id}] {s.title}\n{s.text}" for s in sources)
        research, usage = self._ask(
            Research,
            "Answer only from the provided notes. Write one to three short factual claims. "
            "Each claim must cite exactly one source ID from the notes. "
            "If the notes do not answer the question, return no claims.",
            f"Question: {task['question']}\n\nNotes:\n{notes}",
        )
        allowed = {s.source_id for s in sources}
        claims = [c for c in (research.claims if research else []) if c.source_id in allowed]
        result = {
            "task_id": task["task_id"],
            "claims": [c.text for c in claims],
            "sources": sorted({c.source_id for c in claims}),
            "status": "ok" if claims else "failed",
        }
        return result, usage

    def write(self, question: str, evidence: list, incomplete: list, problems: list):
        evidence_text = "\n".join(
            f"- {claim} (sources: {', '.join(r['sources'])})"
            for r in evidence for claim in r["claims"]
        )
        feedback = ""
        if problems:
            feedback = "\n\nThe reviewer rejected the last draft:\n" + "\n".join(f"- {p}" for p in problems)
        findings, usage = self._ask(
            Findings,
            "Write the findings for a short research brief. Use only the evidence given. "
            "Every finding must list the source IDs that support it, and every source ID "
            "in the evidence must be cited at least once.",
            f"Question: {question}\n\nEvidence:\n{evidence_text}{feedback}",
        )
        rows = [{"claims": [f.text], "sources": f.sources} for f in (findings.items if findings else [])]
        return render_draft(question, rows, incomplete, self.corpus), usage
