# PCAN-Explorer-Automation

Automation scripts and tools for PCAN-Explorer 6, plus the **Market Research Agent** — an autonomous, multi-agent research pipeline powered by Claude.

---

## Market Research Agent

A multi-agent system that autonomously produces comprehensive market research reports.

### Architecture

```
Input Request
      ↓
Orchestrator (Claude + tool_use)
      ↓
┌─────────────────────────────────────┐
│  Parallel Specialist Sub-Agents     │
│  · Web Search       (Tavily API)    │
│  · Competitor Intel (Claude)        │
│  · Data Extraction  (Claude)        │
│  · Regulatory       (Claude)        │
│  · Trend Analyst    (Claude)        │
│  · Validation       (Claude)        │
└─────────────────────────────────────┘
      ↓
Report Generator  →  DOCX / PDF / JSON
```

See `docs/architecture.html` for the interactive visual diagram.

### Quick Start

```bash
cd market-research-agent

# Install dependencies
pip install -r requirements.txt

# Configure API keys
cp .env.example .env
# Edit .env — add ANTHROPIC_API_KEY and TAVILY_API_KEY

# Run a quick research
python main.py \
  --topic "Indian EV 2-wheeler OBC market" \
  --industry "Electric Vehicles" \
  --geography "India" \
  --depth quick \
  --format docx
```

### CLI Options

| Flag | Default | Description |
|------|---------|-------------|
| `--topic` | required | Research topic |
| `--industry` | `""` | Industry sector |
| `--geography` | `""` | Target geography |
| `--depth` | `quick` | `quick` (10 searches) or `deep` (30 searches, all agents) |
| `--format` | `docx` | `docx`, `pdf`, or `json` |
| `--output-dir` | `output` | Directory for generated reports |

### Report Sections

1. Executive Summary
2. Market Sizing (TAM / SAM / SOM, CAGR)
3. Competitor Matrix
4. Trends & Signals
5. Regulatory Landscape
6. Strategic Recommendations
7. Sources

### Project Structure

```
market-research-agent/
├── main.py                         # CLI entry point
├── requirements.txt
├── .env.example
└── src/
    ├── config.py                   # Environment config
    ├── models.py                   # Data models
    ├── agents/
    │   ├── orchestrator.py         # Master planner (Claude tool_use)
    │   ├── web_search_agent.py     # Tavily / SerpAPI search
    │   ├── competitor_intel_agent.py
    │   ├── data_extraction_agent.py
    │   ├── regulatory_agent.py
    │   ├── trend_analyst_agent.py
    │   └── validation_agent.py
    └── output/
        └── report_generator.py     # DOCX / PDF / JSON generation
```

---

## PCAN-Explorer VB-Script

`OpenPE` — opens a PCAN-Explorer 6 project, connects to PEAK hardware,
transmits CAN messages, and saves a trace log. See the file for details.
