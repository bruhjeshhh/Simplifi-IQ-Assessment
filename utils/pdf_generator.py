"""
PDF Report Generator
Produces a polished, personalized company intelligence report for each lead.
Uses ReportLab Platypus for structured, multi-page output.
"""

import os
import re
import logging
from datetime import datetime
from io import BytesIO

import requests
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, Image as RLImage,
)
from reportlab.platypus.flowables import HRFlowable
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

logger = logging.getLogger(__name__)

# ── Palette ────────────────────────────────────────────────────────────────────
NAVY    = colors.HexColor("#0A1628")
TEAL    = colors.HexColor("#00C2A8")
SLATE   = colors.HexColor("#1E3A5F")
LIGHT   = colors.HexColor("#F4F7FB")
MID     = colors.HexColor("#6B7C93")
WHITE   = colors.white
ACCENT  = colors.HexColor("#FF6B35")

W, H = A4
MARGIN = 18 * mm


def _safe(text, fallback="—") -> str:
    return str(text).strip() if text and str(text).strip() not in ("", "None") else fallback


def _fetch_logo(url: str) -> BytesIO | None:
    if not url:
        return None
    try:
        resp = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 200 and "image" in resp.headers.get("content-type", ""):
            return BytesIO(resp.content)
    except Exception:
        pass
    return None


def _styles():
    base = getSampleStyleSheet()
    defs = {
        "cover_company": ParagraphStyle(
            "cover_company", fontName="Helvetica-Bold", fontSize=28,
            textColor=WHITE, leading=34, spaceAfter=6,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub", fontName="Helvetica", fontSize=12,
            textColor=colors.HexColor("#A8C0D6"), leading=18,
        ),
        "section_header": ParagraphStyle(
            "section_header", fontName="Helvetica-Bold", fontSize=13,
            textColor=NAVY, leading=18, spaceBefore=14, spaceAfter=6,
            borderPadding=(0, 0, 4, 0),
        ),
        "body": ParagraphStyle(
            "body", fontName="Helvetica", fontSize=10,
            textColor=colors.HexColor("#2D3748"), leading=16, spaceAfter=6,
        ),
        "label": ParagraphStyle(
            "label", fontName="Helvetica-Bold", fontSize=9,
            textColor=MID, leading=13, spaceAfter=2,
        ),
        "value": ParagraphStyle(
            "value", fontName="Helvetica", fontSize=10,
            textColor=NAVY, leading=14, spaceAfter=8,
        ),
        "chip": ParagraphStyle(
            "chip", fontName="Helvetica-Bold", fontSize=8,
            textColor=WHITE, leading=11,
        ),
        "tag_label": ParagraphStyle(
            "tag_label", fontName="Helvetica-Bold", fontSize=10,
            textColor=TEAL, leading=14,
        ),
        "opportunity_title": ParagraphStyle(
            "opportunity_title", fontName="Helvetica-Bold", fontSize=10,
            textColor=SLATE, leading=14, spaceAfter=2,
        ),
        "opportunity_body": ParagraphStyle(
            "opportunity_body", fontName="Helvetica", fontSize=9,
            textColor=colors.HexColor("#4A5568"), leading=13,
        ),
        "footer": ParagraphStyle(
            "footer", fontName="Helvetica", fontSize=8,
            textColor=MID, leading=11, alignment=TA_CENTER,
        ),
        "hook": ParagraphStyle(
            "hook", fontName="Helvetica-Oblique", fontSize=11,
            textColor=SLATE, leading=17, spaceAfter=8,
            leftIndent=12, rightIndent=12,
        ),
    }
    return defs


def _divider(color=TEAL, width=1.5):
    return HRFlowable(width="100%", thickness=width, color=color, spaceAfter=10, spaceBefore=4)


def _section_title(text: str, styles: dict):
    return [
        Paragraph(text.upper(), styles["section_header"]),
        _divider(TEAL, 1),
    ]


def _kv_table(pairs: list[tuple], styles: dict, col_widths=None):
    avail = W - 2 * MARGIN
    col_widths = col_widths or [avail * 0.35, avail * 0.65]
    data = []
    for k, v in pairs:
        data.append([
            Paragraph(k, styles["label"]),
            Paragraph(_safe(v), styles["value"]),
        ])
    t = Table(data, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
    ]))
    return t


def _opportunity_card(opp: dict, styles: dict, idx: int):
    area = _safe(opp.get("area", ""))
    opportunity = _safe(opp.get("opportunity", ""))
    impact = _safe(opp.get("impact", ""))
    num_color = [TEAL, ACCENT, SLATE][idx % 3]

    avail = W - 2 * MARGIN
    num_w = 24
    content_w = avail - num_w - 8

    num_cell = Paragraph(f"<b>{idx + 1}</b>", ParagraphStyle(
        "n", fontName="Helvetica-Bold", fontSize=14, textColor=num_color, leading=18, alignment=TA_CENTER
    ))
    body_cell = [
        Paragraph(f"{area}", styles["tag_label"]),
        Paragraph(opportunity, styles["opportunity_title"]),
        Paragraph(f"Impact: {impact}", styles["opportunity_body"]),
    ]
    row_data = [[num_cell, body_cell]]
    t = Table(row_data, colWidths=[num_w, content_w])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("ROUNDEDCORNERS", [4]),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ("LINEAFTER", (0, 0), (0, -1), 3, num_color),
    ]))
    return KeepTogether([t, Spacer(1, 6)])


def _cover_page(lead: dict, enriched: dict, logo_data) -> list:
    """Build the full-bleed cover page as a colored table."""
    company = _safe(lead["company"], "Company")
    contact = _safe(lead["name"])
    role    = _safe(lead.get("role"), "")
    date    = datetime.now().strftime("%B %d, %Y")
    industry = _safe(enriched.get("industry", lead.get("industry", "Technology")))

    styles = _styles()

    logo_cell_content: list = []
    if logo_data:
        try:
            img = RLImage(logo_data, width=44, height=44)
            img.hAlign = "LEFT"
            logo_cell_content.append(img)
            logo_cell_content.append(Spacer(1, 8))
        except Exception:
            pass

    logo_cell_content.append(Paragraph("SimplifIQ", ParagraphStyle(
        "brand", fontName="Helvetica-Bold", fontSize=11, textColor=TEAL, leading=14
    )))
    logo_cell_content.append(Paragraph("AI Intelligence Report", ParagraphStyle(
        "brand2", fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#A8C0D6"), leading=12
    )))

    title_content = [
        Spacer(1, 12 * mm),
        Paragraph(company, styles["cover_company"]),
        Paragraph(f"{industry}  ·  {date}", styles["cover_sub"]),
        Spacer(1, 6),
        Paragraph(f"Prepared for {contact}" + (f", {role}" if role else ""), styles["cover_sub"]),
    ]

    avail = W - 2 * MARGIN
    header_row = [logo_cell_content, ""]
    header_table = Table(
        [header_row],
        colWidths=[avail * 0.5, avail * 0.5],
    )
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
    ]))

    cover_bg_table = Table(
        [[header_table], [Spacer(1, 20 * mm)], [title_content]],
        colWidths=[avail],
        rowHeights=[30 * mm, None, None],
    )
    cover_bg_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("ROUNDEDCORNERS", [6]),
    ]))

    return [cover_bg_table, Spacer(1, 8 * mm)]


def generate_report(lead: dict, enriched: dict, output_dir: str) -> str:
    """Generate a personalized PDF report and return the file path."""
    safe_company = re.sub(r"[^\w\-]", "_", lead["company"])[:40]
    timestamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename     = f"SimplifIQ_{safe_company}_{timestamp}.pdf"
    filepath     = os.path.join(output_dir, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=f"SimplifIQ Report — {lead['company']}",
        author="SimplifIQ AI",
    )

    styles = _styles()
    story  = []

    logo_data = _fetch_logo(enriched.get("logo_url", ""))

    story.extend(_cover_page(lead, enriched, logo_data))

    story.extend(_section_title("Executive Summary", styles))
    summary = enriched.get("company_summary", f"{lead['company']} is a growing company.")
    story.append(Paragraph(summary, styles["body"]))

    hook = enriched.get("personalized_hook", "")
    if hook:
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"&quot;{hook}&quot;", styles["hook"]))
    story.append(Spacer(1, 6))

    story.extend(_section_title("Company Profile", styles))
    kv_pairs = [
        ("Company",         lead["company"]),
        ("Industry",        enriched.get("industry") or lead.get("industry") or "—"),
        ("Business Model",  enriched.get("business_model", "—")),
        ("Company Size",    enriched.get("estimated_size", "—")),
        ("Target Customers",enriched.get("target_customers", "—")),
        ("Website",         enriched.get("website_url") or lead.get("website") or "—"),
    ]
    story.append(_kv_table(kv_pairs, styles))
    story.append(Spacer(1, 4))

    value_prop = enriched.get("key_value_proposition", "")
    if value_prop:
        story.append(Paragraph("KEY VALUE PROPOSITION", styles["label"]))
        story.append(Paragraph(value_prop, styles["value"]))

    story.extend(_section_title("Technology & Competitive Landscape", styles))

    tech_stack = enriched.get("likely_tech_stack", [])
    if tech_stack:
        story.append(Paragraph("LIKELY TECHNOLOGY STACK", styles["label"]))
        avail = W - 2 * MARGIN
        chip_w = 80
        cols   = max(1, int(avail // (chip_w + 6)))
        rows   = [tech_stack[i:i + cols] for i in range(0, len(tech_stack), cols)]
        for row in rows:
            cells = []
            for t in row:
                cells.append(Paragraph(str(t), ParagraphStyle(
                    "ch", fontName="Helvetica-Bold", fontSize=8,
                    textColor=SLATE, leading=11, alignment=TA_CENTER,
                )))
            while len(cells) < cols:
                cells.append("")
            chip_table = Table([cells], colWidths=[chip_w] * cols)
            chip_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, WHITE),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("ROUNDEDCORNERS", [3]),
            ]))
            story.append(chip_table)
            story.append(Spacer(1, 4))

    competitive = enriched.get("competitive_context", "")
    if competitive:
        story.append(Spacer(1, 4))
        story.append(Paragraph("COMPETITIVE CONTEXT", styles["label"]))
        story.append(Paragraph(competitive, styles["body"]))

    story.extend(_section_title("Key Challenges Identified", styles))
    challenges = enriched.get("key_challenges", [])
    for i, ch in enumerate(challenges[:5]):
        bullet_style = ParagraphStyle(
            "bullet", parent=styles["body"],
            leftIndent=16, firstLineIndent=-16,
        )
        story.append(Paragraph(f"<b>▸</b>  {_safe(ch)}", bullet_style))

    pain = lead.get("pain_points", "")
    if pain:
        story.append(Spacer(1, 6))
        story.append(Paragraph("STATED PAIN POINTS (FROM FORM)", styles["label"]))
        story.append(Paragraph(pain, styles["body"]))

    story.extend(_section_title("AI & Automation Opportunities", styles))
    opps = enriched.get("ai_automation_opportunities", [])
    for i, opp in enumerate(opps[:4]):
        story.append(_opportunity_card(opp, styles, i))

    story.extend(_section_title("Recommended Next Steps", styles))
    steps = enriched.get("recommended_next_steps", [])
    avail = W - 2 * MARGIN
    for i, step in enumerate(steps[:4]):
        num_p = Paragraph(f"<b>{i + 1}</b>", ParagraphStyle(
            "sn", fontName="Helvetica-Bold", fontSize=12,
            textColor=WHITE, leading=16, alignment=TA_CENTER,
        ))
        step_p = Paragraph(_safe(step), styles["body"])
        row = Table([[num_p, step_p]], colWidths=[22, avail - 22])
        row.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), TEAL),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (1, 0), (1, -1), 10),
        ]))
        story.append(KeepTogether([row, Spacer(1, 5)]))

    story.append(Spacer(1, 8))
    story.extend(_section_title("Prepared For", styles))
    story.append(_kv_table([
        ("Contact",   lead["name"]),
        ("Email",     lead["email"]),
        ("Role",      lead.get("role", "—")),
        ("Company",   lead["company"]),
        ("Submitted", datetime.fromisoformat(lead["submitted_at"]).strftime("%B %d, %Y %H:%M UTC")),
    ], styles))

    story.append(Spacer(1, 10))
    story.append(_divider(colors.HexColor("#CBD5E0"), 0.5))
    story.append(Paragraph(
        f"This report was automatically generated by SimplifIQ AI · {datetime.now().strftime('%Y')} · Confidential",
        styles["footer"],
    ))

    doc.build(story)
    logger.info(f"PDF generated: {filepath}")
    return filepath
