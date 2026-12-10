# S3: Fan-out with Send
tags: send, fan-out, parallel, workers, map, reduce, concurrency, tasks, delegation

A conditional edge can return a list of Send objects, and each Send starts one task of the named node with its own payload.
A node started by Send receives only its payload, not the full graph state.
Tasks started together run in the same step, and the max_concurrency setting in the run config limits how many run at the same time.
