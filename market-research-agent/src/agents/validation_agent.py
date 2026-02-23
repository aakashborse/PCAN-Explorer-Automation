"""
Validation Agent — cross-checks key claims across sources, flags
contradictions, and assigns confidence scores.
"""

import json
import logging

import anthropic

from ..config import Config
from ..models import MarketData, ResearchRequest, SearchResult, ValidationResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a fact-checking analyst.
Given a set of market claims and supporting source material, validate each claim.
Respond ONLY with valid JSON — an array of validation objects.
Each object must have:
  claim            - the original claim text
  is_verified      - true if supported by at least one source, else false
  confidence_score - float 0.0–1.0
  contradictions   - array of strings describing conflicting information found
  sources          - array of supporting URLs or source names"""

USER_PROMPT = """Claims to validate:
{claims}

Source material:
{sources}

Return a JSON array validating each claim."""


class ValidationAgent:
    """
    Uses Claude to cross-check market data claims against source content.
    """

    def __init__(self, config: Config) -> None:
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.model = config.claude_model

    def validate(
        self,
        request: ResearchRequest,
        market_data: list[MarketData],
        search_results: list[SearchResult],
    ) -> list[ValidationResult]:
        if not market_data:
            return []

        # Build claim list
        claims_text = "\n".join(
            f"- {d.metric}: {d.value} ({d.year}) — source: {d.source}"
            for d in market_data[:15]  # cap to avoid token overflow
        )

        # Build source material
        source_text = "\n\n".join(
            f"[{r.url}] {r.title}\n{r.content[:400]}"
            for r in search_results[:20]
        )[:15_000]

        prompt = USER_PROMPT.format(claims=claims_text, sources=source_text)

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
            logger.warning("Validation Agent: failed to parse JSON.")
            return []

        results = [
            ValidationResult(
                claim=item.get("claim", ""),
                is_verified=bool(item.get("is_verified", False)),
                confidence_score=float(item.get("confidence_score", 0.5)),
                contradictions=item.get("contradictions", []),
                sources=item.get("sources", []),
            )
            for item in (data if isinstance(data, list) else [])
        ]

        verified = sum(1 for r in results if r.is_verified)
        logger.info(
            "Validation Agent: %d/%d claims verified.",
            verified,
            len(results),
        )
        return results
