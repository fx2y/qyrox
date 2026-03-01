#!/usr/bin/env python3
"""Generate deterministic RLM benchmark fixtures. Run once; outputs are versioned.

Usage: python -m tests.rlm.fixtures.generate
"""

from __future__ import annotations

import hashlib
import pathlib
import random

OUT = pathlib.Path(__file__).parent
SEED = 42  # never change; fixtures must be stable


def _rng() -> random.Random:
    return random.Random(SEED)


WORDS = [
    "analysis",
    "architecture",
    "benchmark",
    "cache",
    "chunk",
    "circuit",
    "contract",
    "corpus",
    "data",
    "deterministic",
    "digest",
    "dispatch",
    "durable",
    "encoder",
    "epoch",
    "executor",
    "fabric",
    "fixture",
    "freeze",
    "gate",
    "graph",
    "hash",
    "idempotent",
    "infra",
    "ledger",
    "latency",
    "manifest",
    "map",
    "metric",
    "model",
    "needle",
    "node",
    "orchestration",
    "payload",
    "pipeline",
    "policy",
    "port",
    "provenance",
    "query",
    "reduce",
    "registry",
    "replay",
    "retrieval",
    "runtime",
    "schema",
    "seal",
    "segment",
    "sequence",
    "shard",
    "signal",
    "span",
    "store",
    "synthesis",
    "throughput",
    "trace",
    "typed",
    "vector",
    "workflow",
]

NEEDLE_PHRASE = "THE_ANSWER_IS_42"


def _sentence(rng: random.Random, n: int = 12) -> str:
    words = [rng.choice(WORDS) for _ in range(n)]
    return " ".join(words).capitalize() + "."


def _paragraph(rng: random.Random, sents: int = 5) -> str:
    return " ".join(_sentence(rng) for _ in range(sents))


def _section(rng: random.Random, title: str, paras: int = 4) -> str:
    body = "\n\n".join(_paragraph(rng) for _ in range(paras))
    return f"## {title}\n\n{body}"


def make_bigdoc(target_bytes: int = 12_000) -> str:
    """Single large technical document. Target ~12KB for fast CI."""
    rng = _rng()
    sections = []
    titles = [
        "Overview",
        "Architecture",
        "Data Model",
        "Execution Pipeline",
        "Caching Strategy",
        "Retrieval Index",
        "Budget Policy",
        "Replay Semantics",
        "Provenance Guarantees",
        "Benchmarks",
        "Operator Guide",
        "Appendix",
    ]
    for title in titles:
        sections.append(_section(rng, title, paras=4))
        if sum(len(s) for s in sections) >= target_bytes:
            break
    return "\n\n".join(sections)


def make_multidoc() -> str:
    """Three independent documents separated by sentinel dividers."""
    rng = _rng()
    docs = []
    doc_titles = [
        ("Document-A: System Design", 3),
        ("Document-B: Operational Runbook", 3),
        ("Document-C: Performance Analysis", 3),
    ]
    for title, n_paras in doc_titles:
        body = "\n\n".join(_paragraph(rng) for _ in range(n_paras))
        docs.append(f"=== {title} ===\n\n{body}")
    return "\n\n---\n\n".join(docs)


def make_needle() -> str:
    """Haystack document with a unique needle phrase buried mid-document."""
    rng = _rng()
    before = "\n\n".join(_paragraph(rng) for _ in range(6))
    needle_para = (
        f"Critical finding: {NEEDLE_PHRASE}. This metric was recorded during the evaluation phase."
    )
    after = "\n\n".join(_paragraph(rng) for _ in range(6))
    return f"{before}\n\n{needle_para}\n\n{after}"


def main() -> None:
    files = {
        "bigdoc.txt": make_bigdoc(),
        "multidoc.txt": make_multidoc(),
        "needle.txt": make_needle(),
    }
    for name, content in files.items():
        path = OUT / name
        path.write_text(content, encoding="utf-8")
        sha = hashlib.sha256(content.encode()).hexdigest()[:16]
        print(f"  {name}: {len(content)} bytes sha256={sha}")


if __name__ == "__main__":
    main()
