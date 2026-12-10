"""Completion checklist for the editorial research team.

Run with:  pytest -q
All tests use deterministic workers, except the last one, which runs the
Claude worker code against a scripted stand-in model (no API key needed).
"""

from types import SimpleNamespace

import pytest

from editorial_team import approve, pending_approval, report, run, start_service
from editorial_team.claude_workers import Claim, Findings, Finding, Plan, Research
from editorial_team.contracts import MAX_REVISIONS, merge_results
from editorial_team.service import SqliteSaver

QUESTION = "How do LangGraph agents recover from failures?"


@pytest.fixture
def service(tmp_path):
    graph, publisher, _ = start_service(str(tmp_path), mode="deterministic")
    return graph, publisher, tmp_path


def run_to_approval(graph, thread_id, scenario=None):
    config = run(graph, thread_id, QUESTION, scenario)
    return config, pending_approval(graph, config)


@pytest.mark.skipif(SqliteSaver is None, reason="needs langgraph-checkpoint-sqlite")
def test_success_survives_restart_at_approval(service):
    graph, _, workdir = service
    config, pending = run_to_approval(graph, "happy")
    assert pending is not None

    graph, _, _ = start_service(str(workdir), mode="deterministic")   # restart
    final = approve(graph, config, pending["draft_hash"])

    assert final["status"] == "published"
    assert final["receipt"]["replayed"] is False
    assert graph.get_state(config).next == ()
    assert final["trace"][0].startswith("planner")
    assert final["trace"][-1].startswith("publish: receipt")


def test_publication_is_idempotent(service):
    graph, publisher, _ = service
    config, pending = run_to_approval(graph, "idem")
    final = approve(graph, config, pending["draft_hash"])
    again = publisher.publish(final["receipt"]["key"], final["draft"])
    assert again["receipt_id"] == final["receipt"]["receipt_id"]
    assert again["replayed"] is True
    assert publisher.count() == 1


def test_terminates_when_all_research_fails(service):
    graph, _, _ = service
    config = run(graph, "all-fail", QUESTION, {"fail": ["t1", "t2", "t3"]})
    state = graph.get_state(config)
    assert state.next == ()
    assert state.values["status"] == "failed"
    assert state.values["error"] == "no validated evidence"


def test_partial_failure_stays_visible(service):
    graph, _, _ = service
    config, pending = run_to_approval(graph, "partial", {"fail": ["t2"]})
    final = approve(graph, config, pending["draft_hash"])
    assert final["status"] == "published"
    assert final["incomplete"] == ["t2"]
    assert final["results"]["t2"]["status"] == "failed"
    assert "## Gaps" in final["draft"] and "t2" in final["draft"]


def test_duplicate_worker_result_is_merged(service):
    graph, _, _ = service
    config, _ = run_to_approval(graph, "dup", {"duplicate": ["t1"]})
    values = graph.get_state(config).values
    assert len(values["results"]) == 3
    assert values["results"]["t1"]["duplicates"] == 1
    researcher_calls = [c for c in values["costs"] if c["node"].startswith("researcher")]
    assert len(researcher_calls) == 4          # the duplicate's cost is still visible


def test_conflicting_duplicate_is_flagged():
    first = {"t1": {"task_id": "t1", "claims": ["a"], "sources": ["S1"], "status": "ok"}}
    second = {"t1": {"task_id": "t1", "claims": ["b"], "sources": ["S1"], "status": "ok"}}
    merged = merge_results(merge_results({}, first), second)
    assert merged["t1"]["status"] == "conflict"


def test_worker_result_contract_is_enforced():
    with pytest.raises(ValueError, match="missing fields"):
        merge_results({}, {"t1": {"task_id": "t1", "claims": []}})


def test_rejected_draft_is_revised_within_budget(service):
    graph, _, _ = service
    config, pending = run_to_approval(graph, "revise", {"sloppy_drafts": 1})
    values = graph.get_state(config).values
    assert pending is not None
    assert values["status"] == "awaiting_approval"
    assert values["draft_version"] == 2 and values["revisions"] == 1


def test_revision_budget_ends_in_failure(service):
    graph, _, _ = service
    config = run(graph, "budget", QUESTION, {"sloppy_drafts": 10})
    state = graph.get_state(config)
    assert state.next == ()
    assert state.values["status"] == "failed"
    assert state.values["revisions"] == MAX_REVISIONS
    assert state.values["draft_version"] == MAX_REVISIONS + 1


def test_unsupported_route_is_rejected(service):
    graph, publisher, _ = service
    config = run(graph, "bad-route", QUESTION, {"force_route": "publish"})
    values = graph.get_state(config).values
    assert values["status"] == "failed"
    assert "unsupported route" in values["error"]
    assert publisher.count() == 0


def test_wrong_hash_does_not_publish(service):
    graph, publisher, _ = service
    config, _ = run_to_approval(graph, "tampered")
    final = approve(graph, config, "0" * 64)
    assert final["status"] == "rejected"
    assert publisher.count() == 0


def test_report_exposes_costs_and_incomplete_work(service):
    graph, _, _ = service
    config, _ = run_to_approval(graph, "report", {"fail": ["t3"]})
    summary = report(graph.get_state(config).values)
    assert summary["incomplete"] == ["t3"]
    assert summary["worker_calls"] == 1 + 3 + 1 + 1   # planner, researchers, writer, reviewer


class ScriptedModel:
    """Stands in for ChatAnthropic. Picks each prepared answer by the schema asked for and,
    for research, by the task question, because parallel researchers call in any order."""

    def __init__(self, plan, research_by_question, findings):
        self.plan, self.research_by_question, self.findings = plan, research_by_question, findings

    def with_structured_output(self, schema, include_raw=False):
        def invoke(messages):
            prompt = messages[-1][1]
            if schema is Plan:
                parsed = self.plan
            elif schema is Findings:
                parsed = self.findings
            else:
                parsed = next(r for q, r in self.research_by_question.items() if q in prompt)
            raw = SimpleNamespace(usage_metadata={"input_tokens": 100, "output_tokens": 20})
            return {"raw": raw, "parsed": parsed, "parsing_error": None}
        return SimpleNamespace(invoke=invoke)


def test_claude_workers_keep_the_same_contracts(tmp_path):
    model = ScriptedModel(
        plan=Plan(subquestions=["How are checkpoints saved?", "How are repeated actions avoided?",
                                "What stops endless loops?", "An extra question beyond the limit"]),
        research_by_question={
            "checkpoints saved": Research(claims=[Claim(text="State is saved after every step.", source_id="S1")]),
            "repeated actions": Research(claims=[
                Claim(text="An idempotency key prevents a second action.", source_id="S6"),
                Claim(text="Invented claim.", source_id="S99")]),
            "endless loops": Research(claims=[Claim(text="A revision budget ends the loop.", source_id="S5")]),
        },
        findings=Findings(items=[Finding(text="State is saved after every step.", sources=["S1"]),
                                 Finding(text="Idempotency keys stop repeated actions.", sources=["S6"]),
                                 Finding(text="Budgets end loops.", sources=["S5"])]),
    )
    graph, _, info = start_service(str(tmp_path), mode="claude", model=model)
    assert info["workers"] == "claude"
    config = run(graph, "claude", QUESTION)
    pending = pending_approval(graph, config)
    assert pending is not None, graph.get_state(config).values.get("review")

    values = graph.get_state(config).values
    assert len(values["tasks"]) == 3                       # planner output is bounded
    assert values["results"]["t2"]["sources"] == ["S6"]    # S99 claim was dropped
    assert report(values)["input_tokens"] == 500           # 5 model calls x 100


def test_single_agent_baseline_uses_the_same_reviewer():
    from editorial_team.corpus import load_corpus
    from editorial_team.single_agent import single_agent_answer
    corpus = load_corpus()
    offline = single_agent_answer(QUESTION, corpus)
    assert offline["passed"] and offline["calls"] == 1

    model = ScriptedModel(plan=None, research_by_question={},
                          findings=Findings(items=[Finding(text="Checkpoints save state.", sources=["S1"])]))
    live = single_agent_answer(QUESTION, corpus, model=model)
    assert live["passed"] is False                      # skipped S5 and S6
    assert any("not cited" in p for p in live["problems"])
