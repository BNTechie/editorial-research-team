# S6: Idempotent external actions
tags: idempotency, idempotent, duplicate, retry, publish, receipt, external, failure, crash, recover

A node that calls an external service can run again after a crash, because the step was not saved before the process stopped.
An idempotency key lets the external service recognize a repeated request and return the original result instead of acting twice.
The key has to be the same on every retry, so it is built from stable identifiers such as the thread ID and a content hash, not from the time or a random number.
Storing the receipt from the external service in the graph state records what was done and links the final artifact to the run that produced it.
