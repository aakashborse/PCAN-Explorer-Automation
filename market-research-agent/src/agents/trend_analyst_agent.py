"""
Trend Analyst Agent — identifies market signals, tech adoption curves,
and investment flow patterns from aggregated research content.
"""

import json
import logging

import anthropic

from ..config import Config
from ..models import MarketTrend, ResearchRequest, SearchResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a market trend analyst with expertise in technology
adoption, investment patterns, and consumer behaviour.
Given research content, identify the most significant market trends.
Respond ONLY with valid JSON — an array of trend objects.
Each object must have:
  title          - concise trend name (≤ 8 words)
  description    - 2-3 sentence explanation
  signal_strength - "low" | "medium" | "high"
  category       - "tech" | "investment" | "policy" | "consumer"

Focus on forward-looking signals, not historical facts."""

USER_PROMPT = """Research context:
Topic: {topic} | Industry: {industry} | Geography: {geography}

Content:
{content}

Identify the top market trends. Return a JSON array (max 10 trends)."""


class TrendAnalystAgent:
    """
    Extracts market trends and signals using Claude.
    """

    def __init__(self, config: Config) -> None:
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.model = config.claude_model

    def analyse(
        self,
        request: ResearchRequest,
        search_results: list[SearchResult],
    ) -> list[MarketTrend]:
        if not search_results:
            return []

        combined = "\n\n".join(
            f"[{r.title}]\n{r.content[:600]}"
            for r in search_results
        )[:18_000]

        prompt = USER_PROMPT.format(
            topic=request.topic,
            industry=request.industry,
            geography=request.geography,
            content=combined,
        )

        message = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            temperature=0.2,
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
            logger.warning("Trend Analyst Agent: failed to parse JSON.")
            return []

        valid_categories = {"tech", "investment", "policy", "consumer"}
        valid_strengths = {"low", "medium", "high"}

        trends = []
        for item in data if isinstance(data, list) else []:
            category = item.get("category", "tech")
            if category not in valid_categories:
                category = "tech"
            strength = item.get("signal_strength", "medium")
            if strength not in valid_strengths:
                strength = "medium"
            trends.append(
                MarketTrend(
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    signal_strength=strength,
                    category=category,
                )
            )

        logger.info("Trend Analyst Agent: %d trends identified.", len(trends))
        return trends
