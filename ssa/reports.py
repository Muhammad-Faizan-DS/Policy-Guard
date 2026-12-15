"""Read historical job totals and render a portable, aggregate-only report."""

import json
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .outreach import LEVELS, REASONS

fonts = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(fonts / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("VeraBold", str(fonts / "VeraBd.ttf")))


def summaries(db, job=None):
    where, args = ("", ()) if job is None else (" WHERE job=?", (job,))
    reports = {}
    for record in db.execute(
        "SELECT * FROM reports" + where + " ORDER BY job DESC", args
    ):
        reports[record["job"]] = {
            "job": record["job"],
            "recipient": record["recipient"],
            "updated": record["updated"],
            **json.loads(record["body"]),
            "reasons": dict.fromkeys(REASONS, 0),
            "levels": dict.fromkeys(LEVELS, 0),
        }
    # Reconstruct old reports from their own cases, even after the rules change.
    for group in db.execute(
        "SELECT job, reason, level, count(*) AS n FROM emails"
        + where
        + " GROUP BY job, reason, level",
        args,
    ):
        row = reports.get(group["job"])
        if row:
            row["reasons"][group["reason"]] += group["n"]
            row["levels"][group["level"]] += group["n"]
    return list(reports.values())


def pdf(report):
    buf = BytesIO()
    doc = Canvas(buf, pagesize=A4)
    width, height = A4
    ink, muted, violet = "#1B203A", "#56617B", "#634CDB"
    doc.setTitle(f"SSA Outreach - Check #{report['job']}")

    def text(x, y, value, size=11, color=ink, bold=False):
        doc.setFont("VeraBold" if bold else "Vera", size)
        doc.setFillColor(HexColor(color))
        doc.drawString(x, height - y, str(value))

    def rect(x, y, w, h, color, r=6):
        doc.setFillColor(HexColor(color))
        doc.roundRect(x, height - y - h, w, h, r, fill=1, stroke=0)

    def footer():
        text(
            38,
            809,
            "SSA Outreach    /    Fictional students    /    Demo delivery only",
            9,
            muted,
        )
        text(505, 809, f"Page {doc.getPageNumber()}", 9, muted)

    def timestamp(key):
        return datetime.fromtimestamp(report[key], UTC).strftime(
            "%d %b %Y at %H:%M UTC"
        )

    rect(0, 0, width, 118, ink, 0)
    rect(0, 0, 8, 118, violet, 0)
    text(38, 34, "SSA  /  OUTREACH", 10, "#C6BBFF", True)
    text(38, 70, "Student risk report", 26, "#FFFFFF", True)
    text(
        38,
        96,
        f"{report['source']}  /  Check #{report['job']}   -   {timestamp('finished')}",
        11,
        "#E1E4F4",
    )
    text(38, 153, "Check overview", 16, ink, True)
    for i, (label, key) in enumerate(
        [
            ("Students at risk", "students"),
            ("Risk cases", "matches"),
            ("Emails sent", "sent"),
            ("Pending", "pending"),
            ("Skipped", "skipped"),
            ("Failed checks", "failed"),
        ]
    ):
        x, y = 38 + (i % 3) * 176, 169 + (i // 3) * 77
        rect(x, y, 166, 68, "#F3F3FC")
        text(x + 14, y + 23, label, 10, muted)
        text(x + 14, y + 52, report[key], 21, violet, True)

    for y, label, key, palette in [
        (354, "Cases by reason", "reasons", ["#4485D8", "#8164D7", "#EA8944"]),
        (520, "Cases by risk level", "levels", ["#DB495E", "#E9A237", "#18A77E"]),
    ]:
        text(38, y, label, 15, ink, True)
        for i, (item, count) in enumerate(report[key].items()):
            top = y + 21 + i * 32
            text(38, top + 10, item)
            rect(135, top, 372, 12, "#EDF0F6")
            if count:
                length = 372 * count / max(report["matches"], 1)
                rect(135, top, length, 12, palette[i], min(6, length / 2))
            text(524, top + 10, count, 11, ink, True)
    text(
        38,
        661,
        "Each reason counts as one case. A student can appear in more than one case.",
        10,
        muted,
    )
    text(
        38,
        681,
        "Skipped includes rejected drafts, repeat suppression and incomplete records.",
        10,
        muted,
    )
    text(38, 716, "Check notes", 14, ink, True)
    y = 738
    for message in report["problems"] or ["No issues reported."]:
        for line in simpleSplit(message, "Vera", 10, 510):
            if y > 770:
                footer()
                doc.showPage()
                text(
                    38, 48, f"Check #{report['job']}  /  Notes continued", 15, ink, True
                )
                y = 78
            text(38, y, line, 10, muted)
            y += 15
    text(38, 790, "Updated " + timestamp("updated"), 9, muted)
    footer()
    doc.save()
    return buf.getvalue()
