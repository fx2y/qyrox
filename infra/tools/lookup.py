"""Lookup tool adapter backed by Wikimedia search.

Core parsing functions are importable for reuse in FastMCP server (C3A.6).
"""

from __future__ import annotations

import re
from html import unescape

import httpx

from contracts.errors import Blame, Err, Kind
from contracts.tool_lookup import LOOKUP_OUT_META, LookupResult

_SEARCH_URL = "https://en.wikipedia.org/w/rest.php/v1/search/page"
_USER_AGENT = "qyrox/0.1 (live lookup)"
_TAG_RE = re.compile(r"<[^>]+>")


def clean_excerpt(text: str) -> str:
    """Strip HTML tags and normalize whitespace from a Wikipedia excerpt."""
    return " ".join(unescape(_TAG_RE.sub("", text)).split())


def page_to_hit(page: object) -> str | None:
    """Convert a Wikipedia page dict to a ranked text hit string, or None if invalid."""
    if not isinstance(page, dict):
        return None
    title = page.get("title")
    if not isinstance(title, str) or not title.strip():
        return None
    description = page.get("description")
    excerpt = page.get("excerpt")
    parts = [title.strip()]
    if isinstance(description, str) and description.strip():
        parts.append(description.strip())
    if isinstance(excerpt, str):
        cleaned = clean_excerpt(excerpt)
        if cleaned:
            parts.append(cleaned)
    return " - ".join(parts)


def parse_hits(payload: object) -> list[str]:
    """Parse a Wikipedia search API response dict to a list of ranked text hits."""
    if not isinstance(payload, dict):
        return []
    pages = payload.get("pages")
    if not isinstance(pages, list):
        return []
    return [hit for page in pages if (hit := page_to_hit(page)) is not None]


async def _lookup_once(client: httpx.AsyncClient, q: str) -> LookupResult | Err:
    try:
        resp = await client.get(_SEARCH_URL, params={"q": q, "limit": 5})
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        return Err(
            kind=Kind.TOOL,
            retryable=status >= 500 or status == 429,
            blame=Blame.SYS,
            msg=f"wikipedia lookup http {status}",
        )
    except httpx.RequestError as exc:
        return Err(
            kind=Kind.TOOL,
            retryable=True,
            blame=Blame.SYS,
            msg=f"wikipedia lookup transport error: {exc}",
        )

    hits = parse_hits(resp.json())
    return LookupResult(meta=LOOKUP_OUT_META, hits=hits)


async def lookup(q: str, *, client: httpx.AsyncClient | None = None) -> LookupResult | Err:
    """Search live Wikipedia pages and return ranked textual hits."""
    query = q.strip()
    if not query:
        return Err(kind=Kind.TOOL, retryable=False, blame=Blame.USER, msg="lookup query is empty")

    if client is not None:
        return await _lookup_once(client, query)

    async with httpx.AsyncClient(
        headers={"User-Agent": _USER_AGENT},
        follow_redirects=True,
        timeout=20,
    ) as http_client:
        return await _lookup_once(http_client, query)
