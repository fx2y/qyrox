"""Lookup tool adapter: stub implementation returning synthetic hits.

Replace in C2+ with real search backend. Err mapping keeps failures durable.
"""

from contracts.errors import Blame, Err, Kind
from contracts.tool_lookup import LOOKUP_OUT_META, LookupResult


async def lookup(q: str) -> LookupResult | Err:
    """Stub lookup: returns deterministic hits based on query string."""
    try:
        hits = [f"Result for: {q}"]
        return LookupResult(meta=LOOKUP_OUT_META, hits=hits)
    except Exception as exc:
        return Err(kind=Kind.TOOL, retryable=True, blame=Blame.SYS, msg=str(exc))
