"""Compare the single-agent baseline with the editorial team on the same questions.

    python compare.py                    # deterministic (free, shows call counts)
    python compare.py --mode claude      # live comparison, needs ANTHROPIC_API_KEY

Both designs use the same source notes and the same reviewer. The team is
run up to the approval gate; publishing is not part of the comparison.
"""

import argparse
import tempfile

from editorial_team import pending_approval, report, run, start_service
from editorial_team.corpus import load_corpus
from editorial_team.single_agent import single_agent_answer

QUESTIONS = [
    "How do LangGraph agents recover from failures?",
    "How do agents delegate work to parallel workers?",
    "How should a human approve what an agent publishes?",
    "How do you stop an agent loop from running forever?",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="deterministic", choices=["deterministic", "claude"])
    args = parser.parse_args()

    corpus = load_corpus()
    model = None
    if args.mode == "claude":
        from langchain_anthropic import ChatAnthropic
        from editorial_team.claude_workers import DEFAULT_MODEL
        model = ChatAnthropic(model=DEFAULT_MODEL, temperature=0)

    graph, _, _ = start_service(tempfile.mkdtemp(), mode=args.mode, model=model)

    header = f"{'question':<52} {'design':<7} {'passed':<7} {'drafts':>6} {'calls':>5} {'tokens':>7}"
    print(header)
    print("-" * len(header))
    for i, question in enumerate(QUESTIONS):
        single = single_agent_answer(question, corpus, model=model)
        print(f"{question[:50]:<52} {'single':<7} {str(single['passed']):<7} {1:>6} "
              f"{single['calls']:>5} {single['input_tokens'] + single['output_tokens']:>7}")

        config = run(graph, f"compare-{i}", question)
        values = graph.get_state(config).values
        summary = report(values)
        passed = pending_approval(graph, config) is not None
        print(f"{'':<52} {'team':<7} {str(passed):<7} {summary['draft_version']:>6} "
              f"{summary['worker_calls']:>5} {summary['input_tokens'] + summary['output_tokens']:>7}")


if __name__ == "__main__":
    main()
