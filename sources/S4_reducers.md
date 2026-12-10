# S4: Reducers and parallel writes
tags: reducer, parallel, merge, state, annotated, duplicate, results, collect

A state key without a reducer keeps only the latest value written to it.
If two tasks in the same step write the same plain key, LangGraph raises InvalidUpdateError because it has no rule for combining the values.
A reducer declared with Annotated, for example Annotated[list, operator.add], tells LangGraph how to combine writes, here by joining the lists.
A custom reducer function can merge results by a key such as a task ID, which lets the graph detect a duplicate result instead of counting it twice.
