# S2: Pausing for a human with interrupt
tags: interrupt, human, approval, pause, resume, review, command

Calling interrupt inside a node pauses the run and returns the interrupt payload to the caller under the __interrupt__ key.
An interrupt needs a checkpointer, because the paused state has to be stored until someone answers.
The run continues when the caller invokes the graph again on the same thread with Command(resume=value).
On resume the interrupted node runs again from its first line, and this time interrupt returns the resume value, so side effects placed before the interrupt run twice.
