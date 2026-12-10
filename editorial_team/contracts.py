"""Shapes that every worker must respect, and the graph state."""

import operator
from typing import Annotated, Literal

from typing_extensions import TypedDict

MAX_TASKS = 3
MAX_REVISIONS = 2


class Task(TypedDict):
    task_id: str
    question: str


class ResearchResult(TypedDict):
    task_id: str
    claims: list[str]
    sources: list[str]
    status: Literal["ok", "failed", "conflict"]
    duplicates: int


def check_result(result: dict) -> None:
    """Reject a worker result that breaks the contract."""
    required = {"task_id", "claims", "sources", "status"}
    missing = required - result.keys()
    if missing:
        raise ValueError(f"Result missing fields: {sorted(missing)}")
    if result["status"] not in {"ok", "failed"}:
        raise ValueError(f"Unsupported result status: {result['status']!r}")
    if not isinstance(result["claims"], list) or not isinstance(result["sources"], list):
        raise ValueError("claims and sources must be lists")


def merge_results(existing: dict, new: dict) -> dict:
    """Reducer: collect results by task ID; count duplicates, flag conflicts."""
    merged = dict(existing)
    for task_id, result in new.items():
        check_result(result)
        if task_id not in merged:
            merged[task_id] = {**result, "duplicates": 0}
            continue
        kept = dict(merged[task_id])
        kept["duplicates"] += 1
        same = (kept["claims"], kept["sources"]) == (result["claims"], result["sources"])
        if not same:
            kept["status"] = "conflict"
        merged[task_id] = kept
    return merged


class State(TypedDict):
    question: str
    scenario: dict
    tasks: list[Task]
    results: Annotated[dict, merge_results]
    evidence: list[dict]
    incomplete: list[str]
    draft: str
    draft_version: int
    revisions: int
    review: dict
    next_step: str
    approval: dict
    receipt: dict
    status: str
    error: str
    costs: Annotated[list[dict], operator.add]
    trace: Annotated[list[str], operator.add]
