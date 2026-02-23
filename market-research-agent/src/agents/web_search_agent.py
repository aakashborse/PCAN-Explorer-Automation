"""
Web Search Agent — queries Tavily / Perplexity / SerpAPI for news,
reports, and press releases related to the research topic.
"""

import json
import logging
from typing import Optional
import urllib.request
import urllib.parse
import urllib.error

from ..config import Config
from ..models import ResearchDepth, ResearchRequest, SearchResult

logger = logging.getLogger(__name__)


class WebSearchAgent:
    """
    Queries external search APIs and returns structured SearchResult objects.
    Primary: Tavily API.  Fallback: SerpAPI.
    """

    TAVILY_SEARCH_URL = "https://api.tavily.com/search"
    SERP_API_URL = "https://serpapi.com/search.json"

    def __init__(self, config: Config) -> None:
        self.config = config

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def search(self, request: ResearchRequest, extra_queries: Optional[list[str]] = None) -> list[SearchResult]:
        """
        Run a batch of searches for *request* and return consolidated results.

        Args:
            request: The original research request.
            extra_queries: Additional queries injected by the orchestrator.

        Returns:
            Deduplicated list of SearchResult objects.
        """
        max_searches = (
            self.config.deep_search_count
            if request.depth == ResearchDepth.DEEP
            else self.config.quick_search_count
        )
        queries = self._build_queries(request, extra_queries or [])[:max_searches]

        all_results: list[SearchResult] = []
        seen_urls: set[str] = set()

        for query in queries:
            try:
                results = self._search_tavily(query) if self.config.tavily_api_key else []
                if not results and self.config.serp_api_key:
                    results = self._search_serpapi(query)
                for r in results:
                    if r.url not in seen_urls:
                        seen_urls.add(r.url)
                        all_results.append(r)
            except Exception as exc:
                logger.warning("Search failed for query '%s': %s", query, exc)

        logger.info("Web Search Agent: %d unique results collected.", len(all_results))
        return all_results

    # ------------------------------------------------------------------
    # Query generation
    # ------------------------------------------------------------------

    @staticmethod
    def _build_queries(request: ResearchRequest, extra_queries: list[str]) -> list[str]:
        base = f"{request.topic} {request.geography} {request.industry}"
        return [
            f"{base} market overview",
            f"{base} market size revenue",
            f"{base} latest news 2024 2025",
            f"{base} industry report",
            f"{base} key players companies",
            f"{base} growth trends forecast",
            f"{base} challenges opportunities",
            f"{base} press release announcement",
            f"{request.industry} {request.geography} investment funding",
            f"{request.topic} technology innovation",
            *extra_queries,
        ]

    # ------------------------------------------------------------------
    # Tavily
    # ------------------------------------------------------------------

    def _search_tavily(self, query: str) -> list[SearchResult]:
        payload = json.dumps({
            "api_key": self.config.tavily_api_key,
            "query": query,
            "search_depth": "basic",
            "include_answer": False,
            "max_results": 5,
        }).encode()

        req = urllib.request.Request(
            self.TAVILY_SEARCH_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())

        return [
            SearchResult(
                query=query,
                url=r.get("url", ""),
                title=r.get("title", ""),
                content=r.get("content", ""),
                score=r.get("score", 0.0),
            )
            for r in data.get("results", [])
        ]

    # ------------------------------------------------------------------
    # SerpAPI (fallback)
    # ------------------------------------------------------------------

    def _search_serpapi(self, query: str) -> list[SearchResult]:
        params = urllib.parse.urlencode({
            "q": query,
            "api_key": self.config.serp_api_key,
            "num": 5,
        })
        url = f"{self.SERP_API_URL}?{params}"
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read())

        return [
            SearchResult(
                query=query,
                url=r.get("link", ""),
                title=r.get("title", ""),
                content=r.get("snippet", ""),
                score=0.5,
            )
            for r in data.get("organic_results", [])
        ]
