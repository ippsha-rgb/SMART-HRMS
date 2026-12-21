from __future__ import annotations

import csv
from io import BytesIO, StringIO
from typing import Any, Sequence

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def _sanitize_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


def build_csv_bytes(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> bytes:
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow([_sanitize_cell(h) for h in headers])
    for row in rows:
        writer.writerow([_sanitize_cell(v) for v in row])
    return stream.getvalue().encode("utf-8-sig")


def build_excel_bytes(
    sheet_title: str, headers: Sequence[str], rows: Sequence[Sequence[Any]]
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = (sheet_title or "Report")[:31]

    header_fill = PatternFill(start_color="CF8B57", end_color="CF8B57", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws.append([_sanitize_cell(h) for h in headers])
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for row in rows:
        ws.append([_sanitize_cell(v) for v in row])

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 45)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
