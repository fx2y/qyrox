"""Unit tests: live lookup adapter parses Wikimedia search and maps failures."""

from __future__ import annotations

import httpx

from contracts.errors import Err
from contracts.tool_lookup import LOOKUP_OUT_META, LookupResult
from infra.tools.lookup import lookup


async def test_lookup_parses_wikimedia_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "capital of france"
        return httpx.Response(
            200,
            json={
                "pages": [
                    {
                        "title": "List of capitals of France",
                        "description": "",
                        "excerpt": "The capital of France has been <span>Paris</span> since 1944.",
                    },
                    {
                        "title": "Paris",
                        "description": "Capital city of France",
                        "excerpt": "Paris is the capital and most populous city of France.",
                    },
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        result = await lookup("capital of france", client=client)

    assert result == LookupResult(
        meta=LOOKUP_OUT_META,
        hits=[
            "List of capitals of France - The capital of France has been Paris since 1944.",
            "Paris - Capital city of France - Paris is the capital and most populous city of France.",
        ],
    )


async def test_lookup_maps_http_failures_to_err() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, request=request, text="upstream down")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        result = await lookup("capital of france", client=client)

    assert isinstance(result, Err)
    assert result.msg == "wikipedia lookup http 503"
    assert result.retryable is True


async def test_lookup_rejects_empty_queries() -> None:
    result = await lookup("   ")

    assert isinstance(result, Err)
    assert result.msg == "lookup query is empty"
