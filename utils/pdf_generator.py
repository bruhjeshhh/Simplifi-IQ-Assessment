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
