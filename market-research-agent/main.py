#!/usr/bin/env python3
"""
Market Research Agent — Entry Point

Usage:
    python main.py --topic "Indian EV 2-wheeler OBC market" \
                   --industry "Electric Vehicles" \
                   --geography "India" \
                   --depth deep \
                   --format docx

Environment variables (see .env.example):
    ANTHROPIC_API_KEY   Required
    TAVILY_API_KEY      Recommended (primary search)
    PERPLEXITY_API_KEY  Optional (secondary search)
    SERP_API_KEY        Optional (fallback search)
"""

import argparse
import logging
import sys
from pathlib import Path

# Allow running from repo root without installing package
sys.path.insert(0, str(Path(__file__).parent))

from src.agents.orchestrator import Orchestrator
from src.config import load_config
from src.models import OutputFormat, ResearchDepth, ResearchRequest
from src.output.report_generator import ReportGenerator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Autonomous Market Research Agent powered by Claude",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--topic", required=True,
        help='Research topic, e.g. "Indian EV 2-wheeler OBC market"',
    )
    parser.add_argument(
        "--industry", default="",
        help='Industry sector, e.g. "Electric Vehicles"',
    )
    parser.add_argument(
        "--geography", default="",
        help='Target geography, e.g. "India"',
    )
    parser.add_argument(
        "--depth",
        choices=["quick", "deep"],
        default="quick",
        help="Research depth: quick (10 searches) or deep (30 searches, all agents)",
    )
    parser.add_argument(
        "--format",
        choices=["docx", "pdf", "json"],
        default="docx",
        help="Output format",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Directory to save generated reports (default: ./output)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Load config
    try:
        config = load_config()
    except ValueError as exc:
        logger.error("%s", exc)
        sys.exit(1)

    if args.output_dir:
        config.output_dir = args.output_dir

    # Build request
    request = ResearchRequest(
        topic=args.topic,
        industry=args.industry,
        geography=args.geography,
        depth=ResearchDepth(args.depth),
        output_format=OutputFormat(args.format),
    )

    logger.info("=" * 60)
    logger.info("Market Research Agent")
    logger.info("Topic    : %s", request.topic)
    logger.info("Industry : %s", request.industry)
    logger.info("Geography: %s", request.geography)
    logger.info("Depth    : %s", request.depth.value)
    logger.info("Format   : %s", request.output_format.value)
    logger.info("=" * 60)

    # Run orchestrator
    orchestrator = Orchestrator(config)
    results = orchestrator.run(request)

    # Generate report
    generator = ReportGenerator(output_dir=config.output_dir)
    output_paths = generator.generate(results)

    logger.info("=" * 60)
    logger.info("Research complete!")
    for fmt, path in output_paths.items():
        logger.info("  [%s] %s", fmt.upper(), path)
    logger.info("=" * 60)

    # Print executive summary to stdout
    if results.executive_summary:
        print("\n" + "=" * 60)
        print("EXECUTIVE SUMMARY")
        print("=" * 60)
        print(results.executive_summary)

    if results.strategic_recommendations:
        print("\n" + "=" * 60)
        print("STRATEGIC RECOMMENDATIONS")
        print("=" * 60)
        print(results.strategic_recommendations)


if __name__ == "__main__":
    main()
