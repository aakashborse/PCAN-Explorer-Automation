"""
Data models for the Market Research Agent system.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ResearchDepth(str, Enum):
    QUICK = "quick"
    DEEP = "deep"


class OutputFormat(str, Enum):
    DOCX = "docx"
    PDF = "pdf"
    JSON = "json"


@dataclass
class ResearchRequest:
    topic: str
    industry: str
    geography: str
    depth: ResearchDepth = ResearchDepth.QUICK
    output_format: OutputFormat = OutputFormat.DOCX

    def to_prompt(self) -> str:
        return (
            f"Research topic: {self.topic}\n"
            f"Industry: {self.industry}\n"
            f"Geography: {self.geography}\n"
            f"Depth: {self.depth.value}\n"
            f"Output format: {self.output_format.value}"
        )


@dataclass
class SearchResult:
    query: str
    url: str
    title: str
    content: str
    score: float = 0.0


@dataclass
class CompetitorProfile:
    name: str
    products: list[str] = field(default_factory=list)
    pricing: str = ""
    market_position: str = ""
    funding: str = ""
    url: str = ""


@dataclass
class MarketData:
    metric: str
    value: str
    source: str
    year: str = ""
    confidence: float = 1.0


@dataclass
class RegulatoryItem:
    name: str
    authority: str
    description: str
    status: str = ""
    effective_date: str = ""


@dataclass
class MarketTrend:
    title: str
    description: str
    signal_strength: str  # low / medium / high
    category: str  # tech / investment / policy / consumer


@dataclass
class ValidationResult:
    claim: str
    is_verified: bool
    confidence_score: float  # 0.0 - 1.0
    contradictions: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


@dataclass
class ResearchResults:
    request: ResearchRequest
    search_results: list[SearchResult] = field(default_factory=list)
    competitors: list[CompetitorProfile] = field(default_factory=list)
    market_data: list[MarketData] = field(default_factory=list)
    regulatory_items: list[RegulatoryItem] = field(default_factory=list)
    trends: list[MarketTrend] = field(default_factory=list)
    validation: list[ValidationResult] = field(default_factory=list)
    executive_summary: str = ""
    strategic_recommendations: str = ""
    raw_synthesis: str = ""
