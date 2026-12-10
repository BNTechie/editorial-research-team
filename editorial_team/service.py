"""Helpers to start the service, run a question, approve, and report."""

import os
import sqlite3

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from .corpus import load_corpus
from .graph import build_graph
from .publisher import Publisher
from .workers import DeterministicWorkers

try:
    from langgraph.checkpoint.sqlite import SqliteSaver
except ImportError:  # pip install langgraph-checkpoint-sqlite
    SqliteSaver = None

_process_memory_saver = InMemorySaver()


def make_workers(mode: str, corpus: dict, model=None):
    """mode: 'deterministic', 'claude', or 'auto' (Claude if ANTHROPIC_API_KEY is set)."""
    if mode == "auto":
        mode = "claude" if os.environ.get("ANTHROPIC_API_KEY") else "deterministic"
    if mode == "deterministic":
        return DeterministicWorkers(corpus)
    if mode == "claude":
        from .claude_workers import ClaudeWorkers
        return ClaudeWorkers(corpus, model=model)
    raise ValueError(f"Unknown mode: {mode!r}")


def open_checkpointer(workdir: str):
    """SQLite file if available (survives restarts), otherwise process memory."""
    if SqliteSaver is None:
        return _process_memory_saver, "in-memory (lost on restart)"
    connection = sqlite3.connect(os.path.join(workdir, "checkpoints.db"), check_same_thread=False)
    return SqliteSaver(connection), "SQLite file"


def start_service(workdir: str, mode: str = "auto", model=None):
    """Open everything from disk. Calling this again simulates a restart."""
    os.makedirs(workdir, exist_ok=True)
    corpus = load_corpus()
    workers = make_workers(mode, corpus, model=model)
    checkpointer, kind = open_checkpointer(workdir)
    publisher = Publisher(os.path.join(workdir, "publications.db"))
    graph = build_graph(workers, corpus, checkpointer, publisher)
    return graph, publisher, {"workers": workers.name, "checkpointer": kind}


def run(graph, thread_id: str, question: str, scenario: dict | None = None):
    config = {"configurable": {"thread_id": thread_id}}
    graph.invoke({"question": question, "scenario": scenario or {}, "results": {},
                  "costs": [], "trace": []}, config)
    return config


def pending_approval(graph, config):
    state = graph.get_state(config)
    if state.next != ("approval",):
        return None
    return state.tasks[0].interrupts[0].value


def approve(graph, config, draft_hash: str, approved: bool = True):
    return graph.invoke(Command(resume={"approved": approved, "draft_hash": draft_hash}), config)


def report(values: dict) -> dict:
    costs = values.get("costs", [])
    return {
        "status": values.get("status"),
        "error": values.get("error", ""),
        "incomplete": values.get("incomplete", []),
        "draft_version": values.get("draft_version", 0),
        "worker_calls": sum(c["calls"] for c in costs),
        "input_tokens": sum(c["input_tokens"] for c in costs),
        "output_tokens": sum(c["output_tokens"] for c in costs),
        "receipt": values.get("receipt"),
    }
