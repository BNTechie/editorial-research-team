# Live run with Claude

One run of the team with the Claude-backed workers (Claude Haiku 4.5, the default model in `editorial_team/claude_workers.py`), on the question "How do LangGraph agents recover from failures?". The run stopped at the approval step, as intended.

## Trace

```
planner (claude): 3 tasks
  t1: What error handling and recovery mechanisms are built into LangGraph's agent execution framework?
  t2: How do LangGraph agents implement retry logic, fallback strategies, and exception handling during task execution?
  t3: What tools and patterns does LangGraph provide for monitoring, logging, and recovering from agent failures in production environments?
researcher t1: ok ['S1', 'S5']
researcher t2: ok ['S6']
researcher t3: ok ['S5', 'S6']
collect: 3 validated, incomplete=[]
writer: draft v1
reviewer: v1 passed
gate: -> approval
```

Report: status `awaiting_approval`, 6 worker calls, 4,967 input tokens, 1,211 output tokens.

## Draft produced

```markdown
# How do LangGraph agents recover from failures?

## Findings
- LangGraph's checkpointer saves the graph state after every step, allowing recovery by reading the latest saved checkpoint through get_state on a thread. Database-backed checkpointers like SQLite or Postgres enable process continuation after restart. [S1, S5]
- LangGraph includes a recursion_limit setting that stops runs that never reach an end condition by raising GraphRecursionError, and supports explicit counters in state such as revision counts with fixed budgets to end loops with clear status. [S1, S5]
- LangGraph's agent execution framework can record cost entries for every worker call to make the price of retries and duplicates visible in the final state. [S1, S5]
- A node that calls an external service can run again after a crash because the step was not saved before the process stopped. An idempotency key lets the external service recognize a repeated request and return the original result instead of acting twice. [S6]
- An idempotency key for retry logic is built from stable identifiers such as the thread ID and a content hash, not from the time or a random number, to ensure the key remains the same on every retry. [S6]
- Storing the receipt from the external service in the graph state records what was done and links the final artifact to the run that produced it. [S6]

## Sources
- S1: Checkpoints and threads
- S5: Loops, budgets and termination
- S6: Idempotent external actions
```

## What the reviewer missed

The third finding is not supported by its sources. Note S5 says that recording a cost entry for every worker call is good practice. It does not say LangGraph does this; in this project the cost tracking is written in `graph.py`. The reviewer passed the draft because it checks that each finding cites validated notes, not that the note says what the finding claims.

## Single agent vs team on four questions

See `single_vs_team_claude.csv`. The team passed the reviewer on all four questions at the first draft and the single agent on one, at about 4.3 times the tokens (21,881 against 5,048). Each single-agent failure was one retrieved note left uncited.
