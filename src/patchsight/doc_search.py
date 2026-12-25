"""Non-blocking async Tavily documentation search with language domain allowlists."""

from __future__ import annotations

import logging
import os

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"

LANGUAGE_DOMAINS: dict[str, list[str]] = {
    "python": [
        "docs.python.org",
        "docs.pydantic.dev",
        "fastapi.tiangolo.com",
        "docs.pytest.org",
        "peps.python.org",
    ],
    "javascript": [
        "developer.mozilla.org",
        "nodejs.org",
        "www.typescriptlang.org",
        "react.dev",
        "vitejs.dev",
    ],
    "web_ui": [
        "developer.mozilla.org",
        "web.dev",
        "tailwindcss.com",
        "playwright.dev",
        "w3.org",
    ],
}


class DocCitation(BaseModel):
    """Single grounded documentation citation returned by Tavily."""

    title: str
    url: str
    snippet: str
    score: float = 0.0


class AsyncTavilySearch:
    """Direct async `httpx` client for Tavily search API.

    Fails gracefully with an empty list and logged warning — never returns fake static docs.
    """

    def __init__(
        self,
        api_key: str | None = None,
        timeout_sec: float = 15.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("TAVILY_API_KEY")
        self.timeout_sec = timeout_sec
        self._external_client = http_client is not None
        self._client = http_client or httpx.AsyncClient(timeout=timeout_sec)

    async def aclose(self) -> None:
        if not self._external_client:
            await self._client.aclose()

    async def __aenter__(self) -> "AsyncTavilySearch":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def search(
        self,
        query: str,
        *,
        language: str | None = None,
        max_results: int = 5,
        search_depth: str = "basic",
    ) -> list[DocCitation]:
        """Search authoritative docs via Tavily. Returns `[]` on missing key or error."""
        if not self.api_key:
            logger.warning("Tavily search skipped: TAVILY_API_KEY is not configured.")
            return []

        payload: dict[str, object] = {
            "api_key": self.api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": search_depth,
        }
        if language and language.lower() in LANGUAGE_DOMAINS:
            payload["include_domains"] = LANGUAGE_DOMAINS[language.lower()]

        try:
            response = await self._client.post(TAVILY_SEARCH_URL, json=payload)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Tavily search failed for query %r: %s", query, exc)
            return []

        citations: list[DocCitation] = []
        for item in data.get("results") or []:
            url = str(item.get("url") or "").strip()
            title = str(item.get("title") or url).strip()
            snippet = str(item.get("content") or item.get("snippet") or "").strip()
            score = float(item.get("score") or 0.0)
            if url:
                citations.append(DocCitation(title=title, url=url, snippet=snippet, score=score))
        return citations
