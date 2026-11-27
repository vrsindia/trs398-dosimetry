"""PDF for a single Brachy Source QA annexure run — department brand + instruments."""
from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any, Dict, List, Optional


def _dept():
    try:
        from app.pdf_brand import get_dept
        return get_dept()
    except Exception:
        try:
            from app.models import get_department
            return get_department()
        except Exception:
            return None


def _instruments_lines(session: dict) -> List[str]:
    lines = []
    inst = session.get("instrument") or session.get("instruments") or {}
    if isinstance(inst, str) and inst.strip():
        lines.append(inst.strip())
        return lines
    if isinstance(inst, dict):
        for k in ("name", "serial", "calibration_date", "next_due_date", "type"):
            if inst.get(k):
                lines.append("%s: %s" % (k.replace("_", " ").title(), inst[k]))
        return lines
    # from notes markers
    notes = session.get("notes") or ""
    if "instrument:" in notes.lower():
        lines.append(notes)
    return lines


def build_brachy_source_qa_pdf(session: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
    )
    from reportlab.lib.enums import TA_CENTER, TA_LEFT

    try:
        from app.pdf_brand import dept_lines
        brand = dept_lines(_dept())
    except Exception:
        brand = {
            "hospital": "", "name": "", "address": "",
            "footer": 'DOSE pro · Project "GARUDA" · VRS DOSIMETRY SOLUTIONS',
            "signature": "Physicist signature: ______________________",
            "protocol": "Reference: institutional protocol",
        }

    buf = BytesIO()
    annexure = session.get("annexure") or session.get("kind") or "Brachy Source QA"
    title = session.get("title") or annexure

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#1a365d"))
        canvas.setLineWidth(0.8)
        canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#718096"))
        canvas.drawString(18 * mm, 9 * mm, brand.get("footer") or "DOSE pro")
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, "Page %d" % doc.page)
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm,
        topMargin=14 * mm, bottomMargin=20 * mm,
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="HCenter", parent=styles["Heading1"],
        alignment=TA_CENTER, fontSize=14, textColor=colors.HexColor("#1a365d"),
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="SubCenter", parent=styles["Normal"],
        alignment=TA_CENTER, fontSize=9, textColor=colors.HexColor("#4a5568"),
        spaceAfter=2,
    ))
    styles.add(ParagraphStyle(
        name="BodySmall", parent=styles["Normal"], fontSize=9, leading=12,
    ))

    story = []
    if brand.get("hospital") or brand.get("name"):
        story.append(Paragraph(brand.get("hospital") or brand.get("name"), styles["HCenter"]))
    if brand.get("address"):
        story.append(Paragraph(brand["address"], styles["SubCenter"]))
    story.append(Paragraph("Brachytherapy Source QA", styles["HCenter"]))
    story.append(Paragraph(str(title), styles["SubCenter"]))
    story.append(Paragraph(brand.get("protocol") or "", styles["SubCenter"]))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#1a365d")))
    story.append(Spacer(1, 6))

    meta = [
        ["Annexure", str(annexure)],
        ["Performed at", str(session.get("performed_at") or datetime.utcnow().isoformat())],
        ["Performed by", str(session.get("performed_by") or "")],
        ["Overall", str(session.get("overall") or "")],
        ["Machine / unit", str(session.get("linac_name") or session.get("linac_id") or "Brachy")],
    ]
    t = Table(meta, colWidths=[40 * mm, 120 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)
    story.append(Spacer(1, 8))

    inst_lines = _instruments_lines(session)
    if inst_lines:
        story.append(Paragraph("<b>Instrument / survey meter</b>", styles["BodySmall"]))
        for line in inst_lines:
            story.append(Paragraph(str(line), styles["BodySmall"]))
        story.append(Spacer(1, 6))

    results = session.get("results") or []
    data = [["Parameter", "Value"]]
    for item in results:
        if isinstance(item, dict):
            data.append([str(item.get("parameter") or ""), str(item.get("value") or "")])
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            data.append([str(item[0]), str(item[1])])
    if len(data) > 1:
        rt = Table(data, colWidths=[80 * mm, 80 * mm])
        rt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf2f7")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(rt)

    if session.get("formula"):
        story.append(Spacer(1, 8))
        story.append(Paragraph("<b>Formula / notes</b>", styles["BodySmall"]))
        story.append(Paragraph(str(session.get("formula")), styles["BodySmall"]))

    story.append(Spacer(1, 16))
    story.append(Paragraph(brand.get("signature") or "Physicist signature: __________", styles["BodySmall"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(brand.get("footer") or "", styles["SubCenter"]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
