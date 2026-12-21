from __future__ import annotations

from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_payslip_pdf(data: dict[str, Any]) -> bytes:
    """Generate a professional downloadable PDF payslip using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleStyle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SubStyle",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#64748b"),
    )

    elements: list[Any] = []
    elements.append(Paragraph(xml_escape(str(data.get("company_name", "Smart HRMS"))), title_style))
    elements.append(
        Paragraph(
            xml_escape(f"PAYSLIP • {data.get('period_label', '')} • #{data.get('payslip_number', '')}"),
            subtitle_style,
        )
    )
    elements.append(Spacer(1, 14))

    info_rows = [
        ["Employee Name", data.get("employee_name", ""), "Employee ID", data.get("employee_code", "")],
        ["Department", data.get("department", "-"), "Designation", data.get("designation", "-")],
        ["Working Days", str(data.get("working_days", 0)), "Present Days", str(data.get("present_days", 0))],
        ["Paid Leave Days", str(data.get("paid_leave_days", 0)), "Unpaid Absent", str(data.get("unpaid_absent_days", 0))],
        ["Overtime Hours", str(data.get("overtime_hours", 0)), "Status", str(data.get("status", "")).upper()],
    ]
    info_table = Table(info_rows, colWidths=[38 * mm, 50 * mm, 38 * mm, 48 * mm])
    info_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1e293b")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(info_table)
    elements.append(Spacer(1, 16))

    currency = data.get("currency", "USD")
    money = lambda v: f"{currency} {float(v or 0):,.2f}"

    breakdown_rows = [
        ["Earnings", "Amount", "Deductions", "Amount"],
        ["Basic Salary", money(data.get("basic_salary")), "Loss of Pay", money(data.get("loss_of_pay_deduction"))],
        ["Allowances", money(data.get("total_allowances")), "Tax & PF / Other", money(data.get("fixed_deductions"))],
        ["Overtime Pay", money(data.get("overtime_pay")), "", ""],
        ["Gross Salary", money(data.get("gross_salary")), "Total Deductions", money(data.get("total_deductions"))],
    ]
    breakdown_table = Table(breakdown_rows, colWidths=[48 * mm, 39 * mm, 48 * mm, 39 * mm])
    breakdown_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8f885a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f7ede4")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(breakdown_table)
    elements.append(Spacer(1, 14))

    net_table = Table(
        [["NET PAYABLE SALARY", money(data.get("net_salary"))]],
        colWidths=[116 * mm, 58 * mm],
    )
    net_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1f1b17")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 12),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    elements.append(net_table)
    elements.append(Spacer(1, 20))
    elements.append(
        Paragraph(
            "This is a system-generated payslip from Smart HRMS. For discrepancies, please contact your HR department.",
            subtitle_style,
        )
    )

    doc.build(elements)
    return buffer.getvalue()
