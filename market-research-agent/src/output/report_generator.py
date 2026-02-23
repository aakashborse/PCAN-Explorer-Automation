"""
Report Generator — converts ResearchResults into DOCX and JSON outputs.

DOCX sections:
  1. Title Page
  2. Executive Summary
  3. Market Sizing (TAM / SAM / SOM, CAGR table)
  4. Competitor Matrix
  5. Trends & Signals
  6. Regulatory Landscape
  7. Strategic Recommendations
  8. Sources

PDF export: Requires 'docx2pdf' or LibreOffice headless to be installed.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path

from ..models import OutputFormat, ResearchResults

logger = logging.getLogger(__name__)


class ReportGenerator:
    """
    Generates market research reports in DOCX and/or JSON format.
    """

    def __init__(self, output_dir: str = "output") -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def generate(self, results: ResearchResults) -> dict[str, str]:
        """
        Generate report(s) based on the requested output format.

        Returns a dict mapping format name → file path.
        """
        fmt = results.request.output_format
        outputs: dict[str, str] = {}

        # Always produce JSON (useful for API mode / downstream processing)
        json_path = self._save_json(results)
        outputs["json"] = json_path

        if fmt in (OutputFormat.DOCX, OutputFormat.PDF):
            docx_path = self._generate_docx(results)
            outputs["docx"] = docx_path

            if fmt == OutputFormat.PDF:
                pdf_path = self._convert_to_pdf(docx_path)
                if pdf_path:
                    outputs["pdf"] = pdf_path

        return outputs

    # ------------------------------------------------------------------
    # DOCX generation
    # ------------------------------------------------------------------

    def _generate_docx(self, results: ResearchResults) -> str:
        try:
            from docx import Document
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.shared import Pt, RGBColor
        except ImportError:
            logger.warning(
                "python-docx not installed. Run: pip install python-docx. "
                "Falling back to text report."
            )
            return self._generate_text_report(results)

        doc = Document()
        req = results.request

        # ---- Title page ----
        title = doc.add_heading(
            f"Market Research Report\n{req.topic}", level=0
        )
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        meta_para = doc.add_paragraph()
        meta_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        meta_para.add_run(
            f"Industry: {req.industry}  |  Geography: {req.geography}\n"
            f"Generated: {datetime.now().strftime('%B %d, %Y')}  |  "
            f"Depth: {req.depth.value.title()}"
        ).font.color.rgb = RGBColor(0x55, 0x55, 0x55)

        doc.add_page_break()

        # ---- Executive Summary ----
        doc.add_heading("1. Executive Summary", level=1)
        doc.add_paragraph(results.executive_summary or "Summary not generated.")

        # ---- Market Sizing ----
        doc.add_heading("2. Market Sizing", level=1)
        if results.market_data:
            table = doc.add_table(rows=1, cols=4)
            table.style = "Table Grid"
            hdr = table.rows[0].cells
            hdr[0].text = "Metric"
            hdr[1].text = "Value"
            hdr[2].text = "Year"
            hdr[3].text = "Confidence"
            for d in results.market_data:
                row = table.add_row().cells
                row[0].text = d.metric
                row[1].text = d.value
                row[2].text = d.year
                row[3].text = f"{d.confidence:.0%}"
        else:
            doc.add_paragraph("No quantitative market data extracted.")

        # ---- Competitor Matrix ----
        doc.add_heading("3. Competitor Matrix", level=1)
        if results.competitors:
            table = doc.add_table(rows=1, cols=5)
            table.style = "Table Grid"
            hdr = table.rows[0].cells
            for i, col in enumerate(["Company", "Products", "Pricing", "Market Position", "Funding"]):
                hdr[i].text = col
            for c in results.competitors:
                row = table.add_row().cells
                row[0].text = c.name
                row[1].text = ", ".join(c.products[:3])
                row[2].text = c.pricing
                row[3].text = c.market_position
                row[4].text = c.funding
        else:
            doc.add_paragraph("No competitor data extracted.")

        # ---- Trends & Signals ----
        doc.add_heading("4. Trends & Signals", level=1)
        for trend in results.trends:
            para = doc.add_paragraph(style="List Bullet")
            run = para.add_run(f"[{trend.signal_strength.upper()}] {trend.title}: ")
            run.bold = True
            para.add_run(trend.description)

        if not results.trends:
            doc.add_paragraph("No trends identified.")

        # ---- Regulatory Landscape ----
        doc.add_heading("5. Regulatory Landscape", level=1)
        if results.regulatory_items:
            table = doc.add_table(rows=1, cols=4)
            table.style = "Table Grid"
            hdr = table.rows[0].cells
            for i, col in enumerate(["Standard / Regulation", "Authority", "Status", "Description"]):
                hdr[i].text = col
            for r in results.regulatory_items:
                row = table.add_row().cells
                row[0].text = r.name
                row[1].text = r.authority
                row[2].text = r.status
                row[3].text = r.description
        else:
            doc.add_paragraph("No regulatory items identified.")

        # ---- Strategic Recommendations ----
        doc.add_heading("6. Strategic Recommendations", level=1)
        if results.strategic_recommendations:
            # Split bullet lines if present
            for line in results.strategic_recommendations.split("\n"):
                line = line.strip().lstrip("•-* ")
                if line:
                    doc.add_paragraph(line, style="List Bullet")
        else:
            doc.add_paragraph("Recommendations not generated.")

        # ---- Sources ----
        doc.add_heading("7. Sources", level=1)
        seen: set[str] = set()
        for r in results.search_results:
            if r.url and r.url not in seen:
                seen.add(r.url)
                doc.add_paragraph(f"{r.title} — {r.url}", style="List Bullet")

        # ---- Save ----
        filename = self._safe_filename(results.request.topic) + ".docx"
        path = str(self.output_dir / filename)
        doc.save(path)
        logger.info("DOCX report saved: %s", path)
        return path

    # ------------------------------------------------------------------
    # Text fallback (when python-docx unavailable)
    # ------------------------------------------------------------------

    def _generate_text_report(self, results: ResearchResults) -> str:
        req = results.request
        lines = [
            f"MARKET RESEARCH REPORT: {req.topic}",
            f"Industry: {req.industry} | Geography: {req.geography}",
            f"Generated: {datetime.now().strftime('%Y-%m-%d')}",
            "=" * 70,
            "",
            "EXECUTIVE SUMMARY",
            "-" * 40,
            results.executive_summary or "N/A",
            "",
            "MARKET DATA",
            "-" * 40,
        ]
        for d in results.market_data:
            lines.append(f"  {d.metric}: {d.value} ({d.year})")
        lines += ["", "COMPETITORS", "-" * 40]
        for c in results.competitors:
            lines.append(f"  {c.name}: {c.market_position}")
        lines += ["", "TRENDS", "-" * 40]
        for t in results.trends:
            lines.append(f"  [{t.signal_strength.upper()}] {t.title}")
        lines += ["", "REGULATORY", "-" * 40]
        for r in results.regulatory_items:
            lines.append(f"  {r.name} ({r.authority}): {r.description}")
        lines += ["", "STRATEGIC RECOMMENDATIONS", "-" * 40]
        lines.append(results.strategic_recommendations or "N/A")

        filename = self._safe_filename(req.topic) + ".txt"
        path = str(self.output_dir / filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        logger.info("Text report saved: %s", path)
        return path

    # ------------------------------------------------------------------
    # PDF conversion
    # ------------------------------------------------------------------

    def _convert_to_pdf(self, docx_path: str) -> str | None:
        pdf_path = docx_path.replace(".docx", ".pdf")
        try:
            import subprocess
            result = subprocess.run(
                [
                    "libreoffice", "--headless", "--convert-to", "pdf",
                    "--outdir", str(self.output_dir), docx_path,
                ],
                capture_output=True,
                timeout=60,
            )
            if result.returncode == 0 and os.path.exists(pdf_path):
                logger.info("PDF saved: %s", pdf_path)
                return pdf_path
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        try:
            from docx2pdf import convert
            convert(docx_path, pdf_path)
            logger.info("PDF saved: %s", pdf_path)
            return pdf_path
        except ImportError:
            logger.warning("PDF conversion unavailable. Install docx2pdf or LibreOffice.")
            return None

    # ------------------------------------------------------------------
    # JSON export
    # ------------------------------------------------------------------

    def _save_json(self, results: ResearchResults) -> str:
        req = results.request
        payload = {
            "generated_at": datetime.now().isoformat(),
            "request": {
                "topic": req.topic,
                "industry": req.industry,
                "geography": req.geography,
                "depth": req.depth.value,
            },
            "executive_summary": results.executive_summary,
            "strategic_recommendations": results.strategic_recommendations,
            "market_data": [
                {"metric": d.metric, "value": d.value, "year": d.year,
                 "source": d.source, "confidence": d.confidence}
                for d in results.market_data
            ],
            "competitors": [
                {"name": c.name, "products": c.products, "pricing": c.pricing,
                 "market_position": c.market_position, "funding": c.funding, "url": c.url}
                for c in results.competitors
            ],
            "trends": [
                {"title": t.title, "description": t.description,
                 "signal_strength": t.signal_strength, "category": t.category}
                for t in results.trends
            ],
            "regulatory_items": [
                {"name": r.name, "authority": r.authority, "description": r.description,
                 "status": r.status, "effective_date": r.effective_date}
                for r in results.regulatory_items
            ],
            "validation": [
                {"claim": v.claim, "is_verified": v.is_verified,
                 "confidence_score": v.confidence_score,
                 "contradictions": v.contradictions, "sources": v.sources}
                for v in results.validation
            ],
            "sources": [
                {"title": s.title, "url": s.url, "score": s.score}
                for s in results.search_results
            ],
        }

        filename = self._safe_filename(req.topic) + ".json"
        path = str(self.output_dir / filename)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        logger.info("JSON export saved: %s", path)
        return path

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_filename(topic: str) -> str:
        safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in topic)
        safe = safe.strip().replace(" ", "_")[:60]
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"market_research_{safe}_{ts}"
