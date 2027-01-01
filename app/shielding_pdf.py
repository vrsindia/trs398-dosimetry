"""PDF export for shielding calculator (NCRP 151 / IAEA SRS No. 47)."""
from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any, Dict, Optional


def _dept():
    try:
        from app.models import get_department
        return get_department()
    except Exception:
        try:
            from app.department_store import get_department
            return get_department()
        except Exception:
            return None


def build_shielding_pdf(
    result: Dict[str, Any],
    *,
    notes: str = "",
    extra: Optional[Dict[str, Any]] = None,
    form: Optional[Dict[str, Any]] = None,
    prepared_by: str = "",
) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
    )
    from reportlab.lib.enums import TA_CENTER, TA_LEFT

    dept = _dept()
    buf = BytesIO()
    navy = colors.HexColor("#1a365d")
    muted = colors.HexColor("#4a5568")
    light = colors.HexColor("#edf2f7")

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(navy)
        canvas.setLineWidth(0.8)
        canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(muted)
        canvas.drawString(
            18 * mm, 9 * mm,
            'DOSE pro · Project "GARUDA" · VRS DOSIMETRY SOLUTIONS',
        )
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, "Page %d" % doc.page)
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm,
        topMargin=14 * mm, bottomMargin=20 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "T", parent=styles["Heading1"], fontSize=13, alignment=TA_CENTER,
        textColor=navy, fontName="Helvetica-Bold", spaceAfter=2,
    )
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=9, alignment=TA_CENTER,
        textColor=muted, spaceAfter=4,
    )
    body = ParagraphStyle(
        "B", parent=styles["Normal"], fontSize=9, textColor=colors.black,
        leading=12, spaceAfter=3,
    )
    small = ParagraphStyle(
        "Sm", parent=styles["Normal"], fontSize=8, textColor=muted, leading=11,
    )
    h2 = ParagraphStyle(
        "H2", parent=styles["Heading2"], fontSize=11, textColor=navy,
        fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=4,
    )

    story = []

    # Header
    dname = ""
    hospital = ""
    if dept:
        dname = getattr(dept, "name", None) or (dept.get("name") if isinstance(dept, dict) else "") or ""
        hospital = getattr(dept, "hospital", None) or (dept.get("hospital") if isinstance(dept, dict) else "") or ""
    if hospital:
        story.append(Paragraph(str(hospital), title_style))
    if dname:
        story.append(Paragraph(str(dname), sub))
    story.append(Paragraph("SHIELDING CALCULATION WORKSHEET", title_style))
    story.append(Paragraph(
        "NCRP Report No. 151 · IAEA Safety Reports Series No. 47",
        sub,
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=navy, spaceAfter=6))

    meta = [
        ["Date", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")],
        ["Prepared by", prepared_by or "—"],
        ["Mode", str(result.get("mode") or "—").replace("_", " ").title()],
        ["Reference", str(result.get("reference") or "NCRP 151 / IAEA SRS No. 47")],
    ]
    if result.get("formula"):
        meta.append(["Formula", str(result["formula"])])
    t_meta = Table(meta, colWidths=[35 * mm, 140 * mm])
    t_meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 0), (0, -1), navy),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 6))

    # Inputs snapshot
    story.append(Paragraph("Input parameters", h2))
    form = form or {}
    rows_in = []
    pairs = [
        ("Beam / source", result.get("beam") or form.get("beam")),
        ("Material", result.get("material") or form.get("material")),
        ("Workload W (Gy/week at 1 m)", result.get("workload_gy_week") or form.get("workload_gy_week")),
        ("Distance d (m)", result.get("distance_m") or form.get("distance_m")),
        ("Use factor U", result.get("use_factor") or form.get("use_factor")),
        ("Occupancy T", result.get("occupancy") or form.get("occupancy")),
        ("Scatter fraction a", result.get("scatter_fraction") or form.get("scatter_fraction")),
        ("Field area F (cm²)", result.get("field_area_cm2") or form.get("field_area_cm2")),
        ("Leakage fraction", result.get("leakage_fraction") or form.get("leakage_fraction")),
        ("Annual limit (mSv/y)", result.get("annual_limit_msv") or form.get("annual_limit_msv")),
        ("Weekly P (mSv/week)", result.get("weekly_limit_msv")),
        ("TVL₁ (cm)", result.get("tvl_cm")),
    ]
    for label, val in pairs:
        if val is None or val == "":
            continue
        if isinstance(val, float):
            val = f"{val:.6g}"
        rows_in.append([label, str(val)])
    if rows_in:
        t_in = Table(rows_in, colWidths=[70 * mm, 105 * mm])
        t_in.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), light),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e0")),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, light]),
        ]))
        story.append(t_in)

    # Results
    story.append(Paragraph("Results", h2))
    rows_out = []
    if result.get("transmission_B") is not None:
        rows_out.append(["Transmission B required", f"{float(result['transmission_B']):.4e}"])
    if result.get("n_tvl") is not None:
        rows_out.append(["Number of TVL₁", f"{float(result['n_tvl']):.2f}"])
    if result.get("thickness_cm") is not None:
        rows_out.append([
            "Barrier thickness",
            f"{float(result['thickness_cm']):.1f} cm  ({float(result.get('thickness_mm') or result['thickness_cm']*10):.0f} mm)",
        ])
    if result.get("rule"):
        rows_out.append(["Combination rule", str(result["rule"])])
    if result.get("scatter_thickness_cm") is not None:
        rows_out.append(["Scatter thickness", f"{float(result['scatter_thickness_cm']):.1f} cm"])
    if result.get("leakage_thickness_cm") is not None:
        rows_out.append(["Leakage thickness", f"{float(result['leakage_thickness_cm']):.1f} cm"])

    if rows_out:
        t_out = Table(rows_out, colWidths=[70 * mm, 105 * mm])
        t_out.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e6fffa")),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, navy),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TEXTCOLOR", (0, 0), (-1, -1), navy),
        ]))
        story.append(t_out)

    if extra:
        story.append(Paragraph("Scatter & leakage components", h2))
        sc = extra.get("scatter") or {}
        lk = extra.get("leakage") or {}
        comp = [
            ["Component", "B", "Thickness"],
            [
                "Scatter",
                f"{float(sc.get('transmission_B') or 0):.4e}",
                f"{float(sc.get('thickness_cm') or 0):.1f} cm",
            ],
            [
                "Leakage",
                f"{float(lk.get('transmission_B') or 0):.4e}",
                f"{float(lk.get('thickness_cm') or 0):.1f} cm",
            ],
        ]
        t_c = Table(comp, colWidths=[50 * mm, 55 * mm, 55 * mm])
        t_c.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e0")),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(t_c)

    # Notes
    story.append(Paragraph("Notes", h2))
    note_text = (notes or "").strip()
    if note_text:
        for line in note_text.splitlines() or [note_text]:
            story.append(Paragraph(line.replace("&", "&amp;").replace("<", "&lt;"), body))
    else:
        story.append(Paragraph("—", body))

    if result.get("notes"):
        story.append(Spacer(1, 4))
        story.append(Paragraph("Method note", h2))
        story.append(Paragraph(
            str(result["notes"]).replace("&", "&amp;").replace("<", "&lt;"),
            small,
        ))

    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=0.5, color=muted, spaceAfter=4))
    story.append(Paragraph(
        "This worksheet is a calculation aid based on the workload method of NCRP Report No. 151 "
        "and IAEA Safety Reports Series No. 47. It is not a final shielding design report. "
        "Barrier thicknesses for licensing must be verified by a qualified expert using "
        "report-tabulated TVLs, scatter fractions, and national regulations.",
        small,
    ))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Reviewed / approved: ________________________  Date: __________", body))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
