"""Run the editorial research team from the terminal.

    python run_demo.py "How do LangGraph agents recover from failures?"
    python run_demo.py --thread demo-1          # resume a run paused at approval

The human console is this terminal: you approve by typing the first eight
characters of the draft hash shown on screen.
"""

import argparse
import uuid

from editorial_team import approve, pending_approval, report, run, start_service


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?", help="question to research (omit to resume a thread)")
    parser.add_argument("--thread", help="thread ID; reuse it to resume a paused run")
    parser.add_argument("--mode", default="auto", choices=["auto", "deterministic", "claude"])
    parser.add_argument("--workdir", default=".runs")
    args = parser.parse_args()

    graph, _, info = start_service(args.workdir, mode=args.mode)
    print(f"Workers: {info['workers']} | Checkpoints: {info['checkpointer']}")

    thread_id = args.thread or f"run-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}
    existing = graph.get_state(config).values

    if existing:
        print(f"Resuming thread {thread_id}")
    elif args.question:
        print(f"Starting thread {thread_id}")
        run(graph, thread_id, args.question)
    else:
        parser.error("give a question, or --thread for a run that already exists")

    pending = pending_approval(graph, config)
    if pending:
        print("\n" + pending["draft"] + "\n")
        print(f"Draft hash: {pending['draft_hash']}")
        answer = input("Type the first 8 characters of the hash to approve, anything else to reject: ")
        approved = answer.strip() == pending["draft_hash"][:8]
        approve(graph, config, pending["draft_hash"], approved=approved)

    values = graph.get_state(config).values
    print("\nTrace:")
    for line in values.get("trace", []):
        print(f"  {line}")
    print("\nReport:", report(values))


if __name__ == "__main__":
    main()
