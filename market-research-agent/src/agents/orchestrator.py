"""
Orchestrator Agent — the Master Planner.

Uses Claude with tool_use to:
  1. Parse research intent
  2. Dispatch specialist sub-agents (in parallel where possible)
  3. Collect results
  4. Synthesise final research output

The orchestrator drives the entire pipeline and decides which sub-agents
to run and in what order based on the depth setting.
"""

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic

from ..config import Config
from ..models import ResearchDepth, ResearchRequest, ResearchResults
from .competitor_intel_agent import CompetitorIntelAgent
from .data_extraction_agent import DataExtractionAgent
from .regulatory_agent import RegulatoryAgent
from .trend_analyst_agent import TrendAnalystAgent
from .validation_agent import ValidationAgent
from .web_search_agent import WebSearchAgent

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool definitions exposed to the Claude orchestrator
# ---------------------------------------------------------------------------

TOOLS: list[anthropic.types.ToolParam] = [
    {
        "name": "web_search",
        "description": (
            "Search the web for news, reports, and press releases "
            "related to the research topic. Returns a list of search results."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "extra_queries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Additional search queries beyond the defaults.",
                }
            },
            "required": [],
        },
    },
    {
        "name": "analyse_competitors",
        "description": (
            "Extract competitor profiles including products, pricing, "
            "market positioning, and funding from collected web content."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "extract_market_data",
        "description": (
            "Extract quantitative market data: market size, CAGR, "
            "volumes, revenue figures, and other numeric statistics."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "analyse_regulations",
        "description": (
            "Identify regulatory standards, certifications, and policy "
            "updates relevant to the research topic and geography."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "analyse_trends",
        "description": (
            "Identify market trends, technology adoption curves, and "
            "investment flow patterns."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "validate_data",
        "description": (
            "Cross-check extracted market data claims against source "
            "material. Flags contradictions and assigns confidence scores."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "synthesise_report",
        "description": (
            "Synthesise all collected research into an executive summary "
            "and strategic recommendations. Call this LAST."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

ORCHESTRATOR_SYSTEM = """You are an expert market research orchestrator.
Your job is to coordinate specialist research agents to produce a comprehensive
market research report.

You have access to the following tools:
- web_search: Gather raw information from the web
- analyse_competitors: Extract competitor profiles
- extract_market_data: Pull quantitative data
- analyse_regulations: Find regulatory information
- analyse_trends: Identify market trends
- validate_data: Cross-check facts
- synthesise_report: Create final synthesis (call LAST)

For a QUICK research depth: call web_search, then the most relevant
specialist agents (2-3), then synthesise.

For a DEEP research depth: call web_search, then ALL specialist agents
in parallel where possible, then validate, then synthesise.

Always end with synthesise_report."""


class Orchestrator:
    """
    The master planner that coordinates all sub-agents via Claude tool_use.
    """

    def __init__(self, config: Config) -> None:
        self.config = config
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.model = config.claude_model

        # Sub-agent instances
        self._web_search = WebSearchAgent(config)
        self._competitor = CompetitorIntelAgent(config)
        self._data = DataExtractionAgent(config)
        self._regulatory = RegulatoryAgent(config)
        self._trend = TrendAnalystAgent(config)
        self._validation = ValidationAgent(config)

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self, request: ResearchRequest) -> ResearchResults:
        """
        Execute the full research pipeline for *request*.

        Returns a ResearchResults object populated by all sub-agents.
        """
        logger.info(
            "Orchestrator starting: topic='%s', depth=%s",
            request.topic,
            request.depth.value,
        )
        results = ResearchResults(request=request)

        messages: list[anthropic.types.MessageParam] = [
            {
                "role": "user",
                "content": (
                    f"Please conduct comprehensive market research for the following:\n\n"
                    f"{request.to_prompt()}\n\n"
                    "Coordinate the specialist agents to gather and analyse "
                    "all relevant information, then synthesise a complete report."
                ),
            }
        ]

        iteration = 0
        while iteration < self.config.max_agent_iterations:
            iteration += 1
            logger.info("Orchestrator iteration %d", iteration)

            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                temperature=self.config.orchestrator_temperature,
                system=ORCHESTRATOR_SYSTEM,
                tools=TOOLS,
                messages=messages,
            )

            # Append assistant response to message history
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                # Extract final text
                for block in response.content:
                    if hasattr(block, "text"):
                        results.raw_synthesis = block.text
                break

            if response.stop_reason != "tool_use":
                logger.warning("Unexpected stop_reason: %s", response.stop_reason)
                break

            # Process all tool calls in this turn
            tool_results = self._process_tool_calls(response.content, request, results)
            messages.append({"role": "user", "content": tool_results})

        logger.info("Orchestrator complete. Raw synthesis length: %d chars", len(results.raw_synthesis))
        return results

    # ------------------------------------------------------------------
    # Tool dispatch
    # ------------------------------------------------------------------

    def _process_tool_calls(
        self,
        content_blocks: list,
        request: ResearchRequest,
        results: ResearchResults,
    ) -> list[anthropic.types.ToolResultBlockParam]:
        """
        Execute requested tools, potentially in parallel, and return
        tool_result blocks for the next Claude turn.
        """
        tool_calls = [b for b in content_blocks if b.type == "tool_use"]

        # Identify which tools can run in parallel (those without data dependencies)
        parallel_safe = {
            "analyse_competitors",
            "extract_market_data",
            "analyse_regulations",
            "analyse_trends",
        }

        sequential_calls = [t for t in tool_calls if t.name not in parallel_safe]
        parallel_calls = [t for t in tool_calls if t.name in parallel_safe]

        tool_results: list[anthropic.types.ToolResultBlockParam] = []

        # Run sequential tools first
        for tool_call in sequential_calls:
            output = self._dispatch_tool(tool_call.name, tool_call.input, request, results)
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_call.id,
                "content": output,
            })

        # Run parallel-safe tools concurrently
        if parallel_calls:
            futures = {}
            with ThreadPoolExecutor(max_workers=4) as executor:
                for tool_call in parallel_calls:
                    future = executor.submit(
                        self._dispatch_tool,
                        tool_call.name,
                        tool_call.input,
                        request,
                        results,
                    )
                    futures[future] = tool_call

            for future in as_completed(futures):
                tool_call = futures[future]
                try:
                    output = future.result()
                except Exception as exc:
                    output = f"Error in {tool_call.name}: {exc}"
                    logger.error("Tool %s failed: %s", tool_call.name, exc)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call.id,
                    "content": output,
                })

        return tool_results

    def _dispatch_tool(
        self,
        name: str,
        inputs: dict,
        request: ResearchRequest,
        results: ResearchResults,
    ) -> str:
        """Route a single tool call to the appropriate sub-agent."""
        logger.info("Dispatching tool: %s", name)

        if name == "web_search":
            extra = inputs.get("extra_queries", [])
            results.search_results = self._web_search.search(request, extra)
            return (
                f"Web search complete. Collected {len(results.search_results)} "
                f"unique results across {len(inputs.get('extra_queries', []))} extra queries."
            )

        if name == "analyse_competitors":
            results.competitors = self._competitor.extract(request, results.search_results)
            summary = json.dumps(
                [{"name": c.name, "products": c.products[:2]} for c in results.competitors[:5]],
                indent=2,
            )
            return f"Competitor analysis complete. Found {len(results.competitors)} competitors.\n{summary}"

        if name == "extract_market_data":
            results.market_data = self._data.extract(request, results.search_results)
            summary = json.dumps(
                [{"metric": d.metric, "value": d.value} for d in results.market_data[:8]],
                indent=2,
            )
            return f"Market data extraction complete. {len(results.market_data)} data points.\n{summary}"

        if name == "analyse_regulations":
            results.regulatory_items = self._regulatory.extract(request, results.search_results)
            summary = json.dumps(
                [{"name": r.name, "authority": r.authority} for r in results.regulatory_items[:5]],
                indent=2,
            )
            return f"Regulatory analysis complete. {len(results.regulatory_items)} items found.\n{summary}"

        if name == "analyse_trends":
            results.trends = self._trend.analyse(request, results.search_results)
            summary = json.dumps(
                [{"title": t.title, "strength": t.signal_strength} for t in results.trends[:5]],
                indent=2,
            )
            return f"Trend analysis complete. {len(results.trends)} trends identified.\n{summary}"

        if name == "validate_data":
            results.validation = self._validation.validate(
                request, results.market_data, results.search_results
            )
            verified = sum(1 for v in results.validation if v.is_verified)
            return (
                f"Validation complete. {verified}/{len(results.validation)} claims verified."
            )

        if name == "synthesise_report":
            results.executive_summary, results.strategic_recommendations = (
                self._synthesise(request, results)
            )
            return "Synthesis complete. Executive summary and strategic recommendations generated."

        return f"Unknown tool: {name}"

    # ------------------------------------------------------------------
    # Synthesis
    # ------------------------------------------------------------------

    def _synthesise(
        self, request: ResearchRequest, results: ResearchResults
    ) -> tuple[str, str]:
        """
        Ask Claude to write an executive summary and strategic recommendations
        from the aggregated research data.
        """
        data_summary = self._build_synthesis_context(results)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=3000,
            temperature=0.4,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"You are a senior market research analyst. Based on the following "
                        f"research data about '{request.topic}' in {request.geography}, "
                        f"write:\n\n"
                        "1. EXECUTIVE SUMMARY (3-5 paragraphs covering market overview, "
                        "key players, size, and outlook)\n\n"
                        "2. STRATEGIC RECOMMENDATIONS (5-7 bullet points with specific, "
                        "actionable insights)\n\n"
                        f"Research data:\n{data_summary}"
                    ),
                }
            ],
        )

        full_text = response.content[0].text
        # Split on the heading for strategic recommendations
        parts = full_text.split("STRATEGIC RECOMMENDATIONS", 1)
        executive = parts[0].replace("EXECUTIVE SUMMARY", "").strip()
        strategic = ("STRATEGIC RECOMMENDATIONS" + parts[1]).strip() if len(parts) > 1 else ""
        return executive, strategic

    @staticmethod
    def _build_synthesis_context(results: ResearchResults) -> str:
        sections: list[str] = []

        if results.competitors:
            comp_text = "\n".join(
                f"- {c.name}: {c.market_position or 'N/A'} | Products: {', '.join(c.products[:3])}"
                for c in results.competitors[:10]
            )
            sections.append(f"COMPETITORS:\n{comp_text}")

        if results.market_data:
            data_text = "\n".join(
                f"- {d.metric}: {d.value} ({d.year}) [confidence: {d.confidence:.0%}]"
                for d in results.market_data[:12]
            )
            sections.append(f"MARKET DATA:\n{data_text}")

        if results.trends:
            trend_text = "\n".join(
                f"- [{t.signal_strength.upper()}] {t.title}: {t.description[:150]}"
                for t in results.trends[:8]
            )
            sections.append(f"TRENDS:\n{trend_text}")

        if results.regulatory_items:
            reg_text = "\n".join(
                f"- {r.name} ({r.authority}): {r.description}"
                for r in results.regulatory_items[:6]
            )
            sections.append(f"REGULATORY:\n{reg_text}")

        if results.validation:
            verified = [v for v in results.validation if v.is_verified]
            flagged = [v for v in results.validation if not v.is_verified]
            val_text = (
                f"Verified claims: {len(verified)}/{len(results.validation)}\n"
                + "\n".join(
                    f"- UNVERIFIED: {v.claim}" for v in flagged[:5]
                )
            )
            sections.append(f"VALIDATION:\n{val_text}")

        return "\n\n".join(sections) or "No structured data collected."
