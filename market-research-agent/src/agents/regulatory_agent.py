"""
Regulatory Agent — identifies standards, certifications, and policy updates
from sources like AIS / BIS / MoRTH for the target market.
"""

import json
import logging

import anthropic

from ..config import Config
from ..models import RegulatoryItem, ResearchRequest, SearchResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a regulatory compliance expert.
Given web content, extract regulatory and standards information.
Respond ONLY with valid JSON — an array of regulatory items.
Each object must have:
  name         - name of the standard / regulation
  authority    - issuing body (e.g. BIS, MoRTH, AIS)
  description  - one-sentence description
  status       - active / proposed / repealed (leave empty if unknown)
  effective_date - date string (may be empty)"""

USER_PROMPT = """Research context:
Topic: {topic} | Industry: {industry} | Geography: {geography}

Content:
{content}

Extract all regulatory information. Return a JSON array."""


class RegulatoryAgent:
    """
    Uses Claude to identify regulatory items from search result content.
    """

    def __init__(self, config: Config) -> None:
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.model = config.claude_model

    def extract(
        self,
        request: ResearchRequest,
        search_results: list[SearchResult],
    ) -> list[RegulatoryItem]:
        if not search_results:
            return []

        # Filter for potentially regulatory content
        regulatory_keywords = [
            "standard", "regulation", "certification", "compliance",
            "AIS", "BIS", "MoRTH", "policy", "law", "directive", "norm",
        ]
        relevant = [
            r for r in search_results
            if any(kw.lower() in (r.title + r.content).lower() for kw in regulatory_keywords)
        ]
        if not relevant:
            relevant = search_results[:5]

        combined = "\n\n".join(
            f"[{r.title}]\n{r.content[:500]}"
            for r in relevant
        )[:15_000]

        prompt = USER_PROMPT.format(
            topic=request.topic,
            industry=request.industry,
            geography=request.geography,
            content=combined,
        )

        message = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            temperature=0,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        raw = message.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Regulatory Agent: failed to parse JSON.")
            return []

        items = [
            RegulatoryItem(
                name=item.get("name", ""),
                authority=item.get("authority", ""),
                description=item.get("description", ""),
                status=item.get("status", ""),
                effective_date=item.get("effective_date", ""),
            )
            for item in (data if isinstance(data, list) else [])
            if item.get("name")
        ]

        logger.info("Regulatory Agent: %d items extracted.", len(items))
        return items
