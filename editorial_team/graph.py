"""The editorial research team graph.

Workers are injected, so the deterministic and Claude-backed versions run
through the same nodes, routes, reviewer and approval gate.

The `scenario` dict in the input injects faults for testing:
  fail: [task_ids]        researcher returns status "failed" for these tasks
  duplicate: [task_ids]   these tasks are sent to the researcher twice
  sloppy_drafts: n        the first n drafts lose their citations
  force_route: "name"     the review gate proposes this route after a pass
"""

import re

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from .contracts import MAX_REVISIONS, State
from .publisher import draft_hash
from .review import review_draft

ALLOWED_AFTER_REVIEW = {"approval", "writer", "fail"}
_TRAILING_CITATION = re.compile(r"\s*\[S\d+(?:,\s*S\d+)*\]\s*$")


def _cost(node: str, usage: dict) -> list:
    return [{"node": node, **usage}]


def _strip_citations(draft: str) -> str:
    return "\n".join(_TRAILING_CITATION.sub("", line) for line in draft.splitlines())


def build_graph(workers, corpus, checkpointer, publisher):
    def planner(s: State):
        tasks, usage = workers.plan(s["question"])
        return {
            "tasks": tasks,
            "status": "running",
            "costs": _cost("planner", usage),
            "trace": [f"planner ({workers.name}): {len(tasks)} tasks"]
                     + [f"  {t['task_id']}: {t['question']}" for t in tasks],
        }

    def dispatch(s: State):
        if not s["tasks"]:
            return "collect"
        payload = lambda t: {"task": t, "scenario": s["scenario"]}
        sends = [Send("researcher", payload(t)) for t in s["tasks"]]
        for task_id in s["scenario"].get("duplicate", []):
            task = next(t for t in s["tasks"] if t["task_id"] == task_id)
            sends.append(Send("researcher", payload(task)))
        return sends

    def researcher(payload: dict):
        task, scenario = payload["task"], payload["scenario"]
        if task["task_id"] in scenario.get("fail", []):
            result = {"task_id": task["task_id"], "claims": [], "sources": [], "status": "failed"}
            usage = {"calls": 1, "input_tokens": 0, "output_tokens": 0}
        else:
            result, usage = workers.research(task)
        return {
            "results": {task["task_id"]: result},
            "costs": _cost(f"researcher:{task['task_id']}", usage),
            "trace": [f"researcher {task['task_id']}: {result['status']} {result['sources']}"],
        }

    def collect(s: State):
        evidence, incomplete = [], []
        for task in s["tasks"]:
            result = s["results"].get(task["task_id"])
            valid = (
                result is not None
                and result["status"] == "ok"
                and result["claims"]
                and result["sources"]
                and set(result["sources"]) <= corpus.keys()
            )
            (evidence if valid else incomplete).append(result if valid else task["task_id"])
        update = {
            "evidence": evidence,
            "incomplete": incomplete,
            "trace": [f"collect: {len(evidence)} validated, incomplete={incomplete}"],
        }
        if not evidence:
            update.update(status="failed", error="no validated evidence")
        return update

    def after_collect(s: State):
        return "fail" if s["status"] == "failed" else "writer"

    def writer(s: State):
        version = s.get("draft_version", 0) + 1
        problems = s.get("review", {}).get("problems", []) if version > 1 else []
        draft, usage = workers.write(s["question"], s["evidence"], s["incomplete"], problems)
        if version <= s["scenario"].get("sloppy_drafts", 0):
            draft = _strip_citations(draft)
        return {
            "draft": draft,
            "draft_version": version,
            "revisions": s.get("revisions", 0) + (1 if version > 1 else 0),
            "costs": _cost("writer", usage),
            "trace": [f"writer: draft v{version}"],
        }

    def reviewer(s: State):
        problems = review_draft(s["draft"], s["evidence"], s["incomplete"])
        verdict = "passed" if not problems else "; ".join(problems)
        return {
            "review": {"passed": not problems, "problems": problems},
            "costs": _cost("reviewer", {"calls": 1, "input_tokens": 0, "output_tokens": 0}),
            "trace": [f"reviewer: v{s['draft_version']} {verdict}"],
        }

    def review_gate(s: State):
        if s["review"]["passed"]:
            proposed = s["scenario"].get("force_route", "approval")
        elif s["revisions"] < MAX_REVISIONS:
            proposed = "writer"
        else:
            return {"next_step": "fail", "status": "failed",
                    "error": "revision budget exhausted",
                    "trace": ["gate: revision budget exhausted"]}
        if proposed not in ALLOWED_AFTER_REVIEW:
            return {"next_step": "fail", "status": "failed",
                    "error": f"unsupported route: {proposed!r}",
                    "trace": [f"gate: rejected unsupported route {proposed!r}"]}
        update = {"next_step": proposed, "trace": [f"gate: -> {proposed}"]}
        if proposed == "approval":
            update["status"] = "awaiting_approval"
        return update

    def approval(s: State):
        current_hash = draft_hash(s["draft"])
        decision = interrupt({"draft_hash": current_hash, "draft": s["draft"]})
        approved = (
            isinstance(decision, dict)
            and decision.get("approved") is True
            and decision.get("draft_hash") == current_hash
        )
        if not approved:
            return {"approval": {"approved": False}, "status": "rejected",
                    "trace": ["approval: rejected or hash mismatch"]}
        return {"approval": {"approved": True, "draft_hash": current_hash},
                "trace": [f"approval: approved {current_hash[:12]}"]}

    def after_approval(s: State):
        return "publish" if s["approval"]["approved"] else END

    def publish(s: State, config):
        if s["approval"].get("draft_hash") != draft_hash(s["draft"]):
            raise RuntimeError("draft changed after approval")
        key = f"{config['configurable']['thread_id']}:{s['approval']['draft_hash']}"
        receipt = publisher.publish(key, s["draft"])
        return {"receipt": receipt, "status": "published",
                "costs": _cost("publisher", {"calls": 1, "input_tokens": 0, "output_tokens": 0}),
                "trace": [f"publish: receipt {receipt['receipt_id']}"]}

    def fail(s: State):
        return {"status": "failed", "trace": [f"fail: {s.get('error', 'unknown')}"]}

    b = StateGraph(State)
    for name, fn in [("planner", planner), ("researcher", researcher), ("collect", collect),
                     ("writer", writer), ("reviewer", reviewer), ("review_gate", review_gate),
                     ("approval", approval), ("publish", publish), ("fail", fail)]:
        b.add_node(name, fn)
    b.add_edge(START, "planner")
    b.add_conditional_edges("planner", dispatch, ["researcher", "collect"])
    b.add_edge("researcher", "collect")
    b.add_conditional_edges("collect", after_collect, ["writer", "fail"])
    b.add_edge("writer", "reviewer")
    b.add_edge("reviewer", "review_gate")
    b.add_conditional_edges("review_gate", lambda s: s["next_step"],
                            {"approval": "approval", "writer": "writer", "fail": "fail"})
    b.add_conditional_edges("approval", after_approval, ["publish", END])
    b.add_edge("publish", END)
    b.add_edge("fail", END)
    return b.compile(checkpointer=checkpointer)
