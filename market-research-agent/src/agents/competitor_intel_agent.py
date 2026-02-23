"""
Competitor Intelligence Agent — uses Claude to extract competitor profiles
(products, pricing, market positioning, funding) from raw search content.
"""

import json
import logging

import anthropic

from ..config import Config
from ..models import CompetitorProfile, ResearchRequest, SearchResult

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM = """You are a competitive intelligence analyst.
Given web search results, extract structured competitor profiles.
Respond ONLY with valid JSON — an array of competitor objects.
Each object must have these keys:
  name, products (array of strings), pricing, market_position, funding, url
If a field is unknown leave it as an empty string."""

EXTRACTION_PROMPT = """Research context:
Topic: {topic}
Industry: {industry}
Geography: {geography}

Web search content:
{content}

Extract all distinct competitor companies mentioned. Return a JSON array."""


class CompetitorIntelAgent:
    """
    Analyses search results with Claude to produce CompetitorProfile objects.
    """

    def __init__(self, config: Config) -> None:
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.model = config.claude_model

    def extract(
        self,
        request: ResearchRequest,
        search_results: list[SearchResult],
    ) -> list[CompetitorProfile]:
        """
        Extract competitor profiles from *search_results*.

        Batches results to avoid hitting context limits.
        """
        if not search_results:
            return []

        content_chunks = self._chunk_results(search_results, max_chars=12_000)
        all_profiles: dict[str, CompetitorProfile] = {}

        for chunk in content_chunks:
            profiles = self._call_claude(request, chunk)
            for p in profiles:
                # Merge by name to deduplicate across chunks
                if p.name not in all_profiles:
                    all_profiles[p.name] = p
                else:
                    existing = all_profiles[p.name]
                    existing.products = list(set(existing.products + p.products))
                    existing.pricing = existing.pricing or p.pricing
                    existing.market_position = existing.market_position or p.market_position
                    existing.funding = existing.funding or p.funding
                    existing.url = existing.url or p.url

        result = list(all_profiles.values())
        logger.info("Competitor Intel Agent: %d unique competitors found.", len(result))
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _chunk_results(results: list[SearchResult], max_chars: int) -> list[str]:
        chunks: list[str] = []
        current = ""
        for r in results:
            snippet = f"Title: {r.title}\nURL: {r.url}\nContent: {r.content[:500]}\n\n"
            if len(current) + len(snippet) > max_chars and current:
                chunks.append(current)
                current = snippet
            else:
                current += snippet
        if current:
            chunks.append(current)
        return chunks

    def _call_claude(self, request: ResearchRequest, content: str) -> list[CompetitorProfile]:
        prompt = EXTRACTION_PROMPT.format(
            topic=request.topic,
            industry=request.industry,
            geography=request.geography,
            content=content,
        )
        message = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            temperature=0,
            system=EXTRACTION_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text.strip()

        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Competitor agent: failed to parse JSON response.")
            return []

        profiles = []
        for item in data if isinstance(data, list) else []:
            profiles.append(
                CompetitorProfile(
                    name=item.get("name", "Unknown"),
                    products=item.get("products", []),
                    pricing=item.get("pricing", ""),
                    market_position=item.get("market_position", ""),
                    funding=item.get("funding", ""),
                    url=item.get("url", ""),
                )
            )
        return profiles
