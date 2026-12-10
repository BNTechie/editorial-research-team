# Editorial research team

[![tests](https://github.com/BNTechie/editorial-research-team/actions/workflows/tests.yml/badge.svg)](https://github.com/BNTechie/editorial-research-team/actions/workflows/tests.yml)

Companion code for the Medium article [I finished a LangGraph course, then built an editorial research team](MEDIUM-LINK).

![How the team fits together](docs/images/architecture.png)

A LangGraph project in which a small team of agents answers a question with a cited research brief:

1. A **planner** splits the question into at most three research tasks.
2. `Send` fans the tasks out to parallel **researchers**. Every result has `task_id`, `claims`, `sources` and `status`.
3. A custom **reducer** collects results by task ID. Duplicates are counted, conflicting duplicates are flagged, and failures stay visible.
4. A **writer** drafts a brief from validated evidence only.
5. A rule-based **reviewer** checks factual support, completeness and formatting. A rejected draft goes back to the writer, with a budget of two revisions.
6. A **human** approves the exact SHA-256 hash of the draft.
7. A **publisher** runs with an idempotency key, and the graph records its receipt.

Everything runs offline with deterministic workers. Set `ANTHROPIC_API_KEY` and the same graph runs with Claude-backed workers. The graph, the reviewer and the tests stay the same.

## Quick start

The quickest way in is the single notebook, `editorial_research_team.ipynb`. It contains the whole project (source notes, workers, graph and checks) in one file and needs only the pip packages, so it runs from any folder.

To run the project as a package, with its tests and terminal demo:

```bash
cd editorial-research-team
pip install -r requirements.txt
pip install -e .                                            # makes editorial_team importable from any folder
pytest -q                                                   # 14 tests, no API key needed
python run_demo.py "How do LangGraph agents recover from failures?" --thread demo-1
```

The demo stops at the approval step and prints the draft and its hash. Type the first eight characters of the hash to approve. If you quit instead, run `python run_demo.py --thread demo-1` later: the run continues from the saved checkpoint.

`requirements.txt` lists the exact versions the project was tested with, on Python 3.13.

### Running with Claude

```bash
export ANTHROPIC_API_KEY=...        # never commit this; see .env.example
python run_demo.py "How do agents delegate work to parallel workers?" --mode claude
python compare.py --mode claude
```

The model is set in `editorial_team/claude_workers.py` and can be changed with the `EDITORIAL_MODEL` environment variable.

## Project layout

```
editorial_team/
  contracts.py        Task, ResearchResult, merge_results reducer, graph State
  corpus.py           loads the source notes, keyword retrieval
  workers.py          deterministic planner, researcher, writer
  claude_workers.py   Claude-backed versions with the same interface
  review.py           rule-based reviewer
  graph.py            nodes, routes, approval gate, publish step
  publisher.py        stand-in external service with idempotency keys
  service.py          start_service, run, approve, report
  single_agent.py     one-call baseline for comparison
sources/              seven short notes that every claim must cite
tests/                completion checklist as pytest tests
results/              live run with Claude and the result tables (CSV and Excel)
docs/images/          architecture diagram and cover image
editorial_research_team.ipynb   the whole project in one notebook
run_demo.py           terminal demo with human approval
compare.py            single agent vs team on the same questions
```

## Results

`results/live_run_claude.md` records one live run with Claude Haiku 4.5: the plan, the trace, the draft and the token counts. It also shows a finding the reviewer passed although its cited note does not support it.

On four questions, the team's draft passed the reviewer every time at the first attempt, and the single agent's passed once. The team used about 4.3 times the tokens (21,881 against 5,048). Each single-agent failure was one retrieved note left uncited. Details are in `results/single_vs_team_claude.csv`. This is one run of four questions, so read it as an example, not a benchmark.

## Completion checklist

| Requirement | Where | Test |
|---|---|---|
| Ends on success and on failure | `publish`, `fail` and rejected approval all lead to END | `test_success_survives_restart_at_approval`, `test_terminates_when_all_research_fails`, `test_revision_budget_ends_in_failure` |
| Survives a restart at approval | SQLite checkpointer reopened by `start_service` | `test_success_survives_restart_at_approval` |
| Rejects unsupported routes | `review_gate` checks against `ALLOWED_AFTER_REVIEW` | `test_unsupported_route_is_rejected` |
| Handles duplicate worker results | `merge_results` reducer | `test_duplicate_worker_result_is_merged`, `test_conflicting_duplicate_is_flagged` |
| Exposes costs and incomplete work | `costs` list, `incomplete` list, Gaps section | `test_report_exposes_costs_and_incomplete_work`, `test_partial_failure_stays_visible` |
| Trace from request to artifact | `trace` list written by every node | `test_success_survives_restart_at_approval` |
| Human approves the exact draft | hash compared in `approval` and again in `publish` | `test_wrong_hash_does_not_publish` |
| Idempotent publishing with receipt | `Publisher`, key `thread_id:draft_hash` | `test_publication_is_idempotent` |
| Model workers keep the contracts | `ClaudeWorkers` run against a scripted model | `test_claude_workers_keep_the_same_contracts` |

## Design decisions

**Claims must cite local notes.** A model asked about a topic with no material can produce a citation that looks real. Here the researcher only sees the notes it retrieved, claims citing any other ID are dropped, and the reviewer checks every citation against validated evidence.

**The reviewer is not a model.** It checks structure and citations with rules, so it can catch model mistakes instead of sharing them.

**Faults are injected by the graph, not the workers.** The `scenario` field (`fail`, `duplicate`, `sloppy_drafts`, `force_route`) is applied in the graph nodes, so the same failure tests run whichever workers are plugged in.

**Approval is bound to content.** The human approves a hash, not a yes. The publish step checks the hash again before calling the external service.

## Limitations

- The reviewer checks that each finding cites validated notes, not that the note supports the claim. The live run in `results/` shows a finding that passed anyway.
- Retrieval is keyword overlap over seven notes. It is a teaching corpus, not a search engine.
- `Publisher` is a local SQLite table standing in for an external API.
- Without `langgraph-checkpoint-sqlite`, the code falls back to an in-memory checkpointer, which does not survive a real restart.
- The supervisor and hierarchical variants named in the course brief are not implemented yet. `compare.py` currently compares a single agent with the team.

## License and citation

MIT License, see `LICENSE`. If you use this project, GitHub's "Cite this repository" button uses `CITATION.cff`.
