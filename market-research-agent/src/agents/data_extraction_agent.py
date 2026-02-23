"""
Data Extraction Agent — pulls numerical market data (TAM/SAM/SOM, CAGR,
volumes, revenue figures) from raw search content and returns structured
MarketData objects.
"""

import json
import logging

import anthropic

from ..config import Config
from ..models import MarketData, ResearchRequest, SearchResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a market data analyst specialising in extracting
quantitative facts from research documents.
Respond ONLY with valid JSON — an array of market data objects.
Each object must have:
  metric   - what is being measured (e.g. "Market Size")
  value    - the numerical value with units (e.g. "USD 1.2 billion")
  source   - URL or publication name
  year     - the year the data refers to (string, may be empty)
  confidence - a float 0.0–1.0 representing how certain you are

Extract ONLY explicitly stated numbers. Do not estimate."""

USER_PROMPT = """Research context:
Topic: {topic} | Industry: {industry} | Geography: {geography}

Content to analyse:
{content}

Extract all quantitative market data points. Return a JSON array."""


class DataExtractionAgent:
    """
    Extracts numeric market metrics from search results using Claude.
    """

    def __init__(self, config: Config) -> None:
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.model = config.claude_model

    def extract(
        self,
        request: ResearchRequest,
        search_results: list[SearchResult],
    ) -> list[MarketData]:
        if not search_results:
            return []

        # Combine all content; truncate to keep within context limits
        combined = "\n\n".join(
            f"[{r.title}] {r.url}\n{r.content[:600]}"
            for r in search_results
        )[:20_000]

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
            logger.warning("Data Extraction Agent: failed to parse JSON.")
            return []

        results = [
            MarketData(
                metric=item.get("metric", ""),
                value=item.get("value", ""),
                source=item.get("source", ""),
                year=str(item.get("year", "")),
                confidence=float(item.get("confidence", 0.8)),
            )
            for item in (data if isinstance(data, list) else [])
            if item.get("metric") and item.get("value")
        ]

        logger.info("Data Extraction Agent: %d data points extracted.", len(results))
        return results
