# S5: Loops, budgets and termination
tags: loop, retry, revise, revision, budget, limit, recursion, termination, failure, cost

Conditional edges can send a run back to an earlier node, which is how revise-and-review loops are built.
The recursion_limit setting stops a run that never reaches an end condition by raising GraphRecursionError.
An explicit counter in the state, such as a revision count with a fixed budget, ends the loop with a clear status instead of an error.
Recording a cost entry for every worker call makes the price of retries and duplicates visible in the final state.
