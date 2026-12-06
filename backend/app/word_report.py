"""Render a contract review for the participating organizations."""
from datetime import datetime, timezone
from difflib import SequenceMatcher
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


FINDINGS = {
    "aligned": "Meets the requirement",
    "conflicting": "Conflicts with the policy",
    "missing": "Required wording is missing",
    "unclear": "Wording needs clarification",
    "not_applicable": "Outside the scope of this requirement",
}


def labelled(document, label, text):
    paragraph = document.add_paragraph()
    paragraph.add_run(label + "   ").bold = True
    paragraph.add_run(text)
    return paragraph


def approval_table(document, data, party_names):
    table = document.add_table(rows=1, cols=3)
    table.autofit = False
    for col, width in zip(table.columns, (2.1, 2.6, 1.95)):
        col.width = Inches(width)
    for cell, title in zip(table.rows[0].cells, ("Organization", "Representative", "Decision (UTC)")):
        cell.paragraphs[0].add_run(title).bold = True
        shade = OxmlElement("w:shd")
        shade.set(qn("w:fill"), "E8EDF0")
        cell._tc.get_or_add_tcPr().append(shade)
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    approvals = {a["party_id"]: a for a in data["approvals"]}
    for profile in data["party_profiles"]:
        party = profile["party_id"]
        approval = approvals.get(party)
        representative = "Awaiting assignment"
        decision = "Approval not requested"
        if approval:
            representative = next((a["display_name"] for a in profile["assignments"]
                                   if a["user_id"] == approval["authorized_user_id"]), "Assigned representative")
            decision = "Pending"
            if approval["approval_id"]:
                stamp = datetime.fromtimestamp(approval["approved_at"], timezone.utc)
                decision = "Approved\n" + stamp.strftime("%d %b %Y, %H:%M")
        cells = table.add_row().cells
        cells[0].text = party_names[party]
        cells[1].text = representative if approval else next(
            (a["display_name"] for a in profile["assignments"] if a["role"] == "approver"), representative)
        cells[2].text = decision
    for row in table.rows:
        for column, cell in zip(table.columns, row.cells):
            cell.width = column.width
            cell.paragraphs[0].paragraph_format.space_after = Pt(4)


def render_word_report(data, organizations, revisions):
    document = Document()
    section = document.sections[0]
    section.left_margin = section.right_margin = Inches(.9)
    section.top_margin = Inches(.7)
    section.bottom_margin = Inches(.75)
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(5)
    for name, size in (("Title", 25), ("Heading 1", 14)):
        style = document.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(4)
        for border in list(style.element.iter(qn("w:pBdr"))):
            border.getparent().remove(border)

    names = {p["party_id"]: p["shared"].get("legal_name") or organizations[p["organization_id"]]
             for p in data["party_profiles"]}
    version = data["version"]["version"]
    status = data["status"]
    approved = status.startswith("approved")
    review = data["review"]
    document.core_properties.title = data["title"] + " — Contract review"
    document.core_properties.author = "PolicyGuard AI"
    document.add_heading("Contract review report", 0)
    document.add_paragraph(data["title"]).runs[0].bold = True
    status_label = {"approved historical": "PREVIOUSLY APPROVED", "approved": "APPROVED", "draft": "DRAFT"}[status]
    document.add_paragraph(f"Version {version}   ·   {status_label}")
    if approved:
        parties = " and ".join(names.values())
        summary = f"{parties} approved version {version}."
        if status == "approved historical":
            summary += " A later approved version has superseded this one."
    else:
        summary = "This version is awaiting final approval by both parties."
    if review["items"]:
        count = sum(not item["resolved"] for item in review["items"])
        summary += (f" Findings awaiting a decision: {count}." if count else " No findings remain open.")
    elif not review["audit_id"]:
        summary += " A completed policy review is pending."
    document.add_paragraph(summary)

    document.add_heading("Approved contract text" if approved else "Contract text under review", 1)
    document.add_paragraph(data["contract_text"])
    for before, after in revisions:
        old, new = before.splitlines(), after.splitlines()
        changes = [op for op in SequenceMatcher(None, old, new).get_opcodes() if op[0] != "equal"]
        if changes:
            document.add_heading("Changes from the previous draft", 1)
        for _, i, j, k, l in changes:
            if i != j:
                labelled(document, "Earlier wording", "\n".join(old[i:j]))
            if k != l and new[k:l] != data["contract_text"].splitlines():
                labelled(document, "Revised wording", "\n".join(new[k:l]))
            elif k == l:
                document.add_paragraph("This passage was removed.")

    document.add_heading("Policy review", 1)
    closed = {i["requirement"] for i in review["items"] if i["carried"] and i["resolved"]}
    current = {i["requirement"] for i in review["items"] if not i["carried"]}
    for item in review["items"]:
        if item["carried"] and item["resolved"]:
            if item["requirement"] not in current:
                labelled(document, "Earlier finding accepted by both parties", item["requirement"])
            continue
        label = FINDINGS.get(item["classification"], "Review finding")
        if item["carried"]:
            label = "Earlier finding — " + label
        labelled(document, label, item["requirement"])
        if item["classification"] != "aligned" or item["processing_state"] == "needs_review":
            document.add_paragraph(item["explanation"])
            if item["resolved"]:
                document.add_paragraph("Both parties recorded their acceptance of this finding.")
        if not item["resolved"]:
            document.add_paragraph("A review decision is pending.")
        if not item["carried"] and item["requirement"] in closed:
            document.add_paragraph("Both representatives reviewed and closed the earlier finding on this requirement.")
    if not review["items"]:
        document.add_paragraph("No findings have been recorded for this version.")
    sources = [f"{s['filename']} (version {s['version']})" for s in data["sources"] if s["kind"] == "policy"]
    if sources:
        labelled(document, "Policy sources", ", ".join(sources))
    document.add_heading("Party approvals", 1)
    approval_table(document, data, names)
    document.add_paragraph("Approvals record the representatives’ decisions within PolicyGuard.")
    section.footer.paragraphs[0].text = f"PolicyGuard AI   ·   Contract review   ·   Version {version}"
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()

