"""
Professional PDF audit report generator for the Compliance Audit Agent.

Generates polished, multi-section PDF reports from structured audit data
using the fpdf2 library.  Reports include an executive summary, colour-coded
findings table, risk matrix visualisation, actionable recommendations, and
branded header/footer with page numbers.

Usage:
    from reports.pdf_generator import generate_audit_pdf

    pdf_bytes = generate_audit_pdf({
        "title": "SOC 2 Compliance Audit",
        "framework": "SOC 2 Type II",
        "date": "2026-07-13",
        "executive_summary": "Overall the organisation demonstrates …",
        "findings": [
            {
                "title": "Weak password policy",
                "description": "Passwords do not meet minimum length …",
                "risk_level": "High",
                "recommendation": "Enforce 14-char minimum …",
            },
        ],
        "overall_risk": "Medium",
        "confidence_score": 0.87,
    })

    with open("report.pdf", "wb") as f:
        f.write(pdf_bytes)
"""

from __future__ import annotations

import io
import logging
from datetime import datetime
from typing import Any

from fpdf import FPDF

logger = logging.getLogger("compliance_audit.reports")

# ---------------------------------------------------------------------------
# Risk-level colour palette  (R, G, B)
# ---------------------------------------------------------------------------
RISK_COLORS: dict[str, tuple[int, int, int]] = {
    "Critical": (220, 50, 50),
    "High": (255, 165, 0),
    "Medium": (255, 200, 0),
    "Low": (50, 180, 50),
}

# Fallback for unknown risk levels
_DEFAULT_RISK_COLOR: tuple[int, int, int] = (150, 150, 150)


class AuditReportPDF:
    """Generates a professional, multi-section PDF audit report.

    The report layout includes:

    * Branded header with title and metadata
    * Executive summary
    * Colour-coded findings table
    * Risk matrix overview
    * Actionable recommendations
    * Footer with page numbers
    """

    def __init__(self) -> None:
        self._pdf: FPDF | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, audit_data: dict[str, Any]) -> bytes:
        """Render the full audit report and return it as raw PDF bytes.

        Args:
            audit_data: Dictionary containing the audit information.
                Required keys: ``title``, ``date``, ``executive_summary``,
                ``findings``, ``overall_risk``, ``confidence_score``.
                Optional keys: ``framework``.

        Returns:
            The rendered PDF document as ``bytes``.

        Raises:
            KeyError: If a required key is missing from *audit_data*.
            RuntimeError: If PDF generation fails unexpectedly.
        """
        required_keys = {
            "title",
            "date",
            "executive_summary",
            "findings",
            "overall_risk",
            "confidence_score",
        }
        missing = required_keys - set(audit_data.keys())
        if missing:
            raise KeyError(
                f"audit_data is missing required keys: {', '.join(sorted(missing))}"
            )

        logger.info(
            "Generating PDF report: %s (%d findings)",
            audit_data["title"],
            len(audit_data.get("findings", [])),
        )

        self._pdf = FPDF(orientation="P", unit="mm", format="A4")
        self._pdf.set_auto_page_break(auto=True, margin=25)
        self._pdf.set_margins(left=15, top=15, right=15)

        # First page
        self._pdf.add_page()

        # Build sections
        self._add_header(audit_data)
        self._add_executive_summary(audit_data)
        self._add_findings_table(audit_data)
        self._add_risk_matrix(audit_data)
        self._add_recommendations(audit_data)
        self._add_footer(audit_data)

        # Output to bytes
        buf = io.BytesIO()
        self._pdf.output(buf)
        pdf_bytes = buf.getvalue()

        logger.info(
            "PDF report generated successfully (%d bytes)", len(pdf_bytes)
        )
        return pdf_bytes

    # ------------------------------------------------------------------
    # Section renderers (private)
    # ------------------------------------------------------------------

    def _add_header(self, data: dict[str, Any]) -> None:
        """Render the branded report header with title and metadata."""
        pdf = self._pdf
        assert pdf is not None

        # Title bar background
        pdf.set_fill_color(30, 40, 80)
        pdf.rect(0, 0, 210, 45, style="F")

        # Title text
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 22)
        pdf.set_xy(15, 8)
        pdf.cell(180, 12, data["title"], align="L")

        # Subtitle line — framework + date
        pdf.set_font("Helvetica", "", 11)
        pdf.set_xy(15, 22)
        framework = data.get("framework", "")
        subtitle_parts = [f"Date: {data['date']}"]
        if framework:
            subtitle_parts.insert(0, f"Framework: {framework}")
        pdf.cell(180, 8, "  |  ".join(subtitle_parts), align="L")

        # Confidence badge
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_xy(15, 32)
        score = data.get("confidence_score", 0.0)
        pdf.cell(
            180,
            8,
            f"Confidence Score: {score:.0%}",
            align="L",
        )

        # Reset text colour and move cursor below header
        pdf.set_text_color(0, 0, 0)
        pdf.set_y(52)

    def _add_executive_summary(self, data: dict[str, Any]) -> None:
        """Render the executive summary section."""
        pdf = self._pdf
        assert pdf is not None

        self._section_heading("Executive Summary")

        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(50, 50, 50)
        pdf.multi_cell(0, 6, data["executive_summary"])
        pdf.ln(4)

        # Overall risk badge
        overall = data.get("overall_risk", "Unknown")
        r, g, b = RISK_COLORS.get(overall, _DEFAULT_RISK_COLOR)

        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(40, 8, "Overall Risk: ", ln=0)

        pdf.set_fill_color(r, g, b)
        # Use white text on darker badges, dark on lighter
        if overall in ("Critical", "High"):
            pdf.set_text_color(255, 255, 255)
        else:
            pdf.set_text_color(30, 30, 30)
        pdf.cell(35, 8, f"  {overall}  ", ln=1, fill=True)

        pdf.set_text_color(0, 0, 0)
        pdf.ln(4)
        self._horizontal_rule()

    def _add_findings_table(self, data: dict[str, Any]) -> None:
        """Render the colour-coded findings table."""
        pdf = self._pdf
        assert pdf is not None

        findings: list[dict[str, Any]] = data.get("findings", [])
        if not findings:
            return

        self._section_heading("Detailed Findings")

        # Table header
        col_widths = [8, 62, 25, 85]  # #, Title, Risk, Description
        headers = ["#", "Finding", "Risk", "Description"]

        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(30, 40, 80)
        pdf.set_text_color(255, 255, 255)
        for w, h in zip(col_widths, headers):
            pdf.cell(w, 8, h, border=1, fill=True, align="C")
        pdf.ln()

        # Table rows
        pdf.set_font("Helvetica", "", 8)
        for idx, finding in enumerate(findings, start=1):
            risk = finding.get("risk_level", "Unknown")
            r, g, b = RISK_COLORS.get(risk, _DEFAULT_RISK_COLOR)

            # Determine row height based on description length
            desc = finding.get("description", "")
            title = finding.get("title", "Untitled")

            # Truncate long descriptions for table cell
            desc_display = desc if len(desc) <= 120 else desc[:117] + "..."
            title_display = title if len(title) <= 80 else title[:77] + "..."

            row_h = 8

            # Check page break
            if pdf.get_y() + row_h > 270:
                pdf.add_page()
                # Re-draw header row
                pdf.set_font("Helvetica", "B", 9)
                pdf.set_fill_color(30, 40, 80)
                pdf.set_text_color(255, 255, 255)
                for w, h in zip(col_widths, headers):
                    pdf.cell(w, 8, h, border=1, fill=True, align="C")
                pdf.ln()
                pdf.set_font("Helvetica", "", 8)

            # Alternating row background
            if idx % 2 == 0:
                pdf.set_fill_color(240, 242, 248)
            else:
                pdf.set_fill_color(255, 255, 255)

            pdf.set_text_color(30, 30, 30)
            pdf.cell(col_widths[0], row_h, str(idx), border=1, fill=True, align="C")
            pdf.cell(col_widths[1], row_h, title_display, border=1, fill=True)

            # Risk cell with colour
            pdf.set_fill_color(r, g, b)
            if risk in ("Critical", "High"):
                pdf.set_text_color(255, 255, 255)
            else:
                pdf.set_text_color(30, 30, 30)
            pdf.cell(col_widths[2], row_h, risk, border=1, fill=True, align="C")

            # Reset for description
            pdf.set_text_color(30, 30, 30)
            if idx % 2 == 0:
                pdf.set_fill_color(240, 242, 248)
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.cell(col_widths[3], row_h, desc_display, border=1, fill=True)
            pdf.ln()

        pdf.ln(4)
        self._horizontal_rule()

    def _add_risk_matrix(self, data: dict[str, Any]) -> None:
        """Render a visual risk distribution summary."""
        pdf = self._pdf
        assert pdf is not None

        findings: list[dict[str, Any]] = data.get("findings", [])
        if not findings:
            return

        self._section_heading("Risk Distribution")

        # Count findings per risk level
        risk_counts: dict[str, int] = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
        for f in findings:
            level = f.get("risk_level", "Unknown")
            if level in risk_counts:
                risk_counts[level] += 1
            else:
                risk_counts[level] = risk_counts.get(level, 0) + 1

        total = len(findings)

        # Check for page break
        if pdf.get_y() + 50 > 270:
            pdf.add_page()

        # Draw horizontal bar chart
        bar_x = 55
        max_bar_width = 110
        bar_height = 10

        for level in ("Critical", "High", "Medium", "Low"):
            count = risk_counts.get(level, 0)
            r, g, b = RISK_COLORS.get(level, _DEFAULT_RISK_COLOR)
            pct = (count / total) if total > 0 else 0
            bar_w = max(max_bar_width * pct, 0)

            y = pdf.get_y()

            # Label
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(50, 50, 50)
            pdf.set_xy(15, y)
            pdf.cell(38, bar_height, level, align="R")

            # Bar
            if bar_w > 0:
                pdf.set_fill_color(r, g, b)
                pdf.rect(bar_x, y, bar_w, bar_height, style="F")

            # Count label
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(30, 30, 30)
            pdf.set_xy(bar_x + bar_w + 2, y)
            pdf.cell(20, bar_height, f"{count} ({pct:.0%})")

            pdf.set_y(y + bar_height + 2)

        pdf.ln(4)
        self._horizontal_rule()

    def _add_recommendations(self, data: dict[str, Any]) -> None:
        """Render the recommendations section."""
        pdf = self._pdf
        assert pdf is not None

        findings: list[dict[str, Any]] = data.get("findings", [])
        recommendations = [
            f for f in findings if f.get("recommendation")
        ]
        if not recommendations:
            return

        self._section_heading("Recommendations")

        # Sort by risk severity
        risk_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
        recommendations.sort(
            key=lambda f: risk_order.get(f.get("risk_level", ""), 99)
        )

        for idx, finding in enumerate(recommendations, start=1):
            risk = finding.get("risk_level", "Unknown")
            r, g, b = RISK_COLORS.get(risk, _DEFAULT_RISK_COLOR)

            # Check page break
            if pdf.get_y() + 20 > 270:
                pdf.add_page()

            # Recommendation number & title
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(30, 40, 80)
            pdf.cell(0, 7, f"{idx}. {finding.get('title', 'Untitled')}", ln=1)

            # Risk badge inline
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_fill_color(r, g, b)
            if risk in ("Critical", "High"):
                pdf.set_text_color(255, 255, 255)
            else:
                pdf.set_text_color(30, 30, 30)
            pdf.cell(22, 6, risk, fill=True, align="C")
            pdf.ln(8)

            # Recommendation text
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(50, 50, 50)
            pdf.multi_cell(0, 5, finding["recommendation"])
            pdf.ln(4)

        pdf.set_text_color(0, 0, 0)
        self._horizontal_rule()

    def _add_footer(self, data: dict[str, Any]) -> None:
        """Add a footer block with generation metadata and page numbers.

        Page numbers are rendered via the FPDF ``footer`` override, but
        this method adds a closing statement on the final page.
        """
        pdf = self._pdf
        assert pdf is not None

        # Check page break
        if pdf.get_y() + 30 > 270:
            pdf.add_page()

        pdf.ln(6)
        self._horizontal_rule()
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(130, 130, 130)
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        pdf.cell(
            0,
            6,
            f"Report generated on {generated_at}  |  "
            f"Confidence: {data.get('confidence_score', 0):.0%}  |  "
            f"Page {pdf.page_no()}/{{nb}}",
            align="C",
            ln=1,
        )
        pdf.cell(
            0,
            6,
            "This report was generated by the Compliance Audit Agent. "
            "Contents should be verified by a qualified auditor.",
            align="C",
            ln=1,
        )

        # Register alias for total page count
        pdf.alias_nb_pages()

        pdf.set_text_color(0, 0, 0)

    # ------------------------------------------------------------------
    # Utility helpers
    # ------------------------------------------------------------------

    def _section_heading(self, title: str) -> None:
        """Render a styled section heading with an accent bar."""
        pdf = self._pdf
        assert pdf is not None

        pdf.ln(3)

        # Accent bar
        y = pdf.get_y()
        pdf.set_fill_color(30, 40, 80)
        pdf.rect(15, y, 3, 9, style="F")

        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(30, 40, 80)
        pdf.set_x(21)
        pdf.cell(0, 9, title, ln=1)

        pdf.set_text_color(0, 0, 0)
        pdf.ln(2)

    def _horizontal_rule(self) -> None:
        """Draw a thin horizontal rule across the page width."""
        pdf = self._pdf
        assert pdf is not None

        y = pdf.get_y()
        pdf.set_draw_color(200, 200, 200)
        pdf.set_line_width(0.3)
        pdf.line(15, y, 195, y)
        pdf.ln(4)


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

def generate_audit_pdf(audit_data: dict[str, Any]) -> bytes:
    """Generate a professional PDF audit report from structured data.

    This is a convenience wrapper around :class:`AuditReportPDF`.

    Args:
        audit_data: Audit data dictionary — see :meth:`AuditReportPDF.generate`
            for the expected schema.

    Returns:
        The rendered PDF as ``bytes``.
    """
    generator = AuditReportPDF()
    return generator.generate(audit_data)
