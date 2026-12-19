"""In-memory CSV, Excel and PDF summaries from explicitly selected sections."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass
from html import escape
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from saleq.analytics.eda import safe_csv

MAX_CELL = 2000
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


@dataclass(frozen=True)
class Report:
    metadata: dict[str, str]
    sections: dict[str, pd.DataFrame]


def clean_text(value: Any) -> str:
    return INVALID_XML.sub("", str(value))[:MAX_CELL]


def spreadsheet_value(value: Any) -> Any:
    if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value if math.isfinite(float(value)) else None
    text = clean_text(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def report_tables(report: Report) -> dict[str, pd.DataFrame]:
    metadata = list(report.metadata.items())
    if not any(key == "Platform" for key, _ in metadata):
        metadata.append(("Platform", "SaleIQ — Sales Analytics"))
    tables = {"Report information": pd.DataFrame(metadata, columns=["Item", "Details"])}
    tables.update(report.sections)
    return tables


def to_csv(report: Report) -> bytes:
    rows = []
    for section, frame in report_tables(report).items():
        columns = [clean_text(c) for c in frame.columns]
        for row_number, row in enumerate(frame.itertuples(index=False, name=None), start=1):
            for column, value in zip(columns, row):
                rows.append({"Section": section, "Row": row_number, "Field": column, "Value": spreadsheet_value(value)})
    # safe_csv performs formula protection; text is already escaped for Excel too.
    return safe_csv(pd.DataFrame(rows, columns=["Section", "Row", "Field", "Value"]))


def to_excel(report: Report) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    used = set()
    for title, frame in report_tables(report).items():
        name = re.sub(r"[\\/*?:\[\]]", " ", title)[:31] or "Report"
        original = name
        i = 2
        while name.casefold() in used:
            suffix = f" {i}"
            name = original[:31-len(suffix)] + suffix
            i += 1
        used.add(name.casefold())
        sheet = workbook.create_sheet(name)
        sheet.append([spreadsheet_value(c) for c in frame.columns])
        for row in frame.itertuples(index=False, name=None):
            sheet.append([spreadsheet_value(value) for value in row])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="343C92")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for column in sheet.columns:
            letter = get_column_letter(column[0].column)
            sheet.column_dimensions[letter].width = min(48, max(14, max(len(str(c.value or "")) for c in column[:101]) + 2))
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if isinstance(cell.value, float):
                    cell.number_format = '#,##0.00;[Red]-#,##0.00'
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def to_pdf(report: Report) -> bytes:
    out = io.BytesIO()
    document = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=18*mm, rightMargin=18*mm,
                                 topMargin=15*mm, bottomMargin=15*mm, title="SaleIQ business report")
    styles = getSampleStyleSheet()
    title = ParagraphStyle("SaleIQTitle", parent=styles["Title"], textColor=colors.HexColor("#172554"), alignment=TA_LEFT)
    heading = ParagraphStyle("SaleIQHeading", parent=styles["Heading2"], textColor=colors.HexColor("#4338ca"), spaceBefore=10)
    body = ParagraphStyle("SaleIQCell", parent=styles["BodyText"], fontSize=7, leading=9, wordWrap="CJK")
    header = ParagraphStyle("SaleIQHeadCell", parent=body, textColor=colors.white)
    story = [Paragraph("SaleIQ · Sales Analytics", title), Spacer(1, 5*mm)]
    for name, frame in report_tables(report).items():
        story.append(Paragraph(escape(clean_text(name)), heading))
        if frame.empty:
            story.append(Paragraph("No supported records for this section.", body))
            continue
        # Split wide tables into readable blocks rather than squeezing columns.
        for start in range(0, len(frame.columns), 6):
            part = frame.iloc[:, start:start+6]
            def para(value, style):
                formatted = spreadsheet_value(value)
                text = clean_text("" if formatted is None else formatted)
                if len(text) > 300:
                    text = text[:297] + "..."
                return Paragraph(escape(text).replace("\n", "<br/>"), style)
            rows = [[para(c, header) for c in part.columns]]
            rows.extend([[para(value, body) for value in row] for row in part.itertuples(index=False, name=None)])
            table = LongTable(rows, repeatRows=1, colWidths=[document.width / max(len(part.columns), 1)] * len(part.columns), hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#343c92")),
                ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f3f5fb")]),
                ("VALIGN",(0,0),(-1,-1),"TOP"), ("GRID",(0,0),(-1,-1),.25,colors.HexColor("#d9dfeb")),
                ("LEFTPADDING",(0,0),(-1,-1),5), ("RIGHTPADDING",(0,0),(-1,-1),5),
                ("TOPPADDING",(0,0),(-1,-1),4), ("BOTTOMPADDING",(0,0),(-1,-1),4),
            ]))
            story.extend([table, Spacer(1, 3*mm)])
    document.build(story)
    return out.getvalue()
