# S1: Checkpoints and threads
tags: checkpoint, checkpointer, thread, state, persistence, restart, memory, recover, recovery

A checkpointer saves the graph state after every step, and each saved state belongs to a thread identified by a thread_id.
Calling get_state on a thread reads the latest saved checkpoint and does not run any node.
InMemorySaver keeps checkpoints in the memory of the running process, so they are lost when the process stops.
A database-backed checkpointer such as the SQLite or Postgres saver writes checkpoints to storage, so a new process can continue a thread after a restart.
