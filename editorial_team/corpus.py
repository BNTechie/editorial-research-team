"""Local source notes that every claim must cite."""

import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SOURCE_DIR = Path(__file__).resolve().parent.parent / "sources"
_WORD = re.compile(r"[a-z_]+")
_STOPWORDS = {
    "the", "and", "for", "with", "how", "what", "does", "when", "why", "are",
    "can", "this", "that", "from", "into", "its", "use", "used", "using",
}


@dataclass(frozen=True)
class Source:
    source_id: str
    title: str
    tags: frozenset
    sentences: tuple

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


def _fold(word: str) -> str:
    # Crude plural folding so "failures" matches the tag "failure"
    return word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word


def _words(text: str) -> set:
    return {_fold(w) for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOPWORDS}


def load_corpus(source_dir: Path = DEFAULT_SOURCE_DIR) -> dict:
    corpus = {}
    for path in sorted(Path(source_dir).glob("S*.md")):
        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
        header = lines[0].lstrip("# ")
        source_id, title = (part.strip() for part in header.split(":", 1))
        tags = frozenset(t.strip() for t in lines[1].removeprefix("tags:").split(","))
        sentences = tuple(line for line in lines[2:] if line)
        corpus[source_id] = Source(source_id, title, tags, sentences)
    if not corpus:
        raise FileNotFoundError(f"No source notes found in {source_dir}")
    return corpus


def retrieve(query: str, corpus: dict, k: int = 1) -> list:
    """Rank sources by keyword overlap. Tags count double."""
    query_words = _words(query)
    scored = []
    for source in corpus.values():
        tag_words = _words(" ".join(source.tags))
        score = 2 * len(query_words & tag_words) + len(query_words & _words(source.text))
        if score > 0:
            scored.append((score, source.source_id, source))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [source for _, _, source in scored[:k]]
