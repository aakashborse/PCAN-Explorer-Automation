"""
Configuration management for the Market Research Agent.
"""

import os
from dataclasses import dataclass


@dataclass
class Config:
    # Claude API
    anthropic_api_key: str
    claude_model: str = "claude-sonnet-4-5"

    # Search APIs
    tavily_api_key: str = ""
    perplexity_api_key: str = ""
    serp_api_key: str = ""

    # Search settings
    quick_search_count: int = 10
    deep_search_count: int = 30

    # Output
    output_dir: str = "output"

    # Orchestrator
    max_agent_iterations: int = 5
    orchestrator_temperature: float = 0.3
    agent_temperature: float = 0.1


def load_config() -> Config:
    """Load configuration from environment variables."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY environment variable is required. "
            "Copy .env.example to .env and fill in your API keys."
        )
    return Config(
        anthropic_api_key=api_key,
        claude_model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5"),
        tavily_api_key=os.environ.get("TAVILY_API_KEY", ""),
        perplexity_api_key=os.environ.get("PERPLEXITY_API_KEY", ""),
        serp_api_key=os.environ.get("SERP_API_KEY", ""),
        quick_search_count=int(os.environ.get("QUICK_SEARCH_COUNT", "10")),
        deep_search_count=int(os.environ.get("DEEP_SEARCH_COUNT", "30")),
        output_dir=os.environ.get("OUTPUT_DIR", "output"),
    )
