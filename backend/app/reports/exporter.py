"""PDF, Excel (.xlsx), and CSV report exporters."""

import csv
from io import BytesIO, StringIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def export_report_csv(report: dict[str, Any]) -> bytes:
    """Export plant-level report table and summary header to CSV bytes."""
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["SmartFarm Report", report["report_type"].upper(), "Demo Data" if report["is_demo"] else "Real Hardware"])
    writer.writerow(["Farm", report["farm_name"]])
    writer.writerow(["Period Start", str(report["period_start"])])
    writer.writerow(["Period End", str(report["period_end"])])
    writer.writerow(["Total Plants", report["total_plants"]])
    writer.writerow(["Plants Inspected", report["plants_inspected"]])
    writer.writerow(["Plants Irrigated", report["plants_irrigated"]])
    writer.writerow(["No Irrigation Required", report["plants_no_irrigation_required"]])
    writer.writerow(["Failed Operations", report["failed_irrigation_operations"]])
    writer.writerow(["Total Water Consumed (L)", report["total_water_consumed_liters"]])
    writer.writerow([])
    writer.writerow([
        "Plant ID",
        "Name",
        "Type",
        "Status",
        "Inspections",
        "Irrigations",
        "Failed",
        "Moisture (%)",
        "Temp (C)",
        "Salinity (mS/cm)",
        "Water (mL)",
        "Water Measurement",
    ])
    for row in report["plants_table"]:
        writer.writerow([
            row["plant_code"],
            row["name"],
            row["plant_type"],
            row["status"],
            row["inspections"],
            row["irrigations"],
            row["failed_irrigations"],
            row["latest_moisture"] if row["latest_moisture"] is not None else "N/A",
            row["latest_temperature"] if row["latest_temperature"] is not None else "N/A",
            row["latest_salinity"] if row["latest_salinity"] is not None else "N/A",
            row["water_consumed_ml"],
            row["water_amount_type"],
        ])
    return buf.getvalue().encode("utf-8-sig")


def export_report_excel(report: dict[str, Any]) -> bytes:
    """Export report summary and plant table to a formatted Excel (.xlsx) workbook."""
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary"

    header_fill = PatternFill(start_color="14532D", end_color="14532D", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws_sum.append(["SmartFarm Agricultural Irrigation Report", ""])
    ws_sum["A1"].font = Font(size=14, bold=True, color="14532D")
    ws_sum.append(["Farm Name", report["farm_name"]])
    ws_sum.append(["Report Type", report["report_type"].capitalize()])
    ws_sum.append(["Data Source", "Simulated Demo Data" if report["is_demo"] else "Real Hardware Telemetry"])
    ws_sum.append(["Total Plants", report["total_plants"]])
    ws_sum.append(["Plants Inspected", report["plants_inspected"]])
    ws_sum.append(["Plants Irrigated", report["plants_irrigated"]])
    ws_sum.append(["No Irrigation Required", report["plants_no_irrigation_required"]])
    ws_sum.append(["Failed Operations", report["failed_irrigation_operations"]])
    ws_sum.append(["Total Water Consumed (Liters)", report["total_water_consumed_liters"]])
    ws_sum.append(["Avg Soil Moisture (%)", report["avg_soil_moisture"] if report["avg_soil_moisture"] is not None else "N/A"])
    ws_sum.append(["Avg Soil Temperature (C)", report["avg_soil_temperature"] if report["avg_soil_temperature"] is not None else "N/A"])
    ws_sum.append(["Avg Soil Salinity (mS/cm)", report["avg_soil_salinity"] if report["avg_soil_salinity"] is not None else "N/A"])
    ws_sum.append(["Robot Operating Time (min)", report["robot_operating_minutes"]])
    ws_sum.column_dimensions["A"].width = 32
    ws_sum.column_dimensions["B"].width = 28

    ws_plants = wb.create_sheet("Plants")
    cols = [
        "Plant ID",
        "Name",
        "Plant Type",
        "Status",
        "Inspections",
        "Irrigations",
        "Failed",
        "Moisture (%)",
        "Temperature (C)",
        "Salinity (mS/cm)",
        "Water (mL)",
        "Water Type",
    ]
    ws_plants.append(cols)
    for cell in ws_plants[1]:
        cell.fill = header_fill
        cell.font = header_font

    for row in report["plants_table"]:
        ws_plants.append([
            row["plant_code"],
            row["name"],
            row["plant_type"],
            row["status"],
            row["inspections"],
            row["irrigations"],
            row["failed_irrigations"],
            row["latest_moisture"],
            row["latest_temperature"],
            row["latest_salinity"],
            row["water_consumed_ml"],
            row["water_amount_type"],
        ])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_report_pdf(report: dict[str, Any]) -> bytes:
    """Export formatted SmartFarm summary + plant table to PDF bytes using ReportLab."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"SmartFarm {report['report_type'].title()} Report")
    styles = getSampleStyleSheet()
    elements = []

    mode_badge = "DEMO DATA" if report["is_demo"] else "REAL HARDWARE TELEMETRY"
    elements.append(Paragraph(f"<b>SmartFarm — {report['report_type'].capitalize()} Irrigation Report</b>", styles["Title"]))
    elements.append(Paragraph(f"Farm: {report['farm_name']} | Source: {mode_badge}", styles["Normal"]))
    elements.append(Paragraph(f"Period: {report['period_start'].strftime('%Y-%m-%d %H:%M')} to {report['period_end'].strftime('%Y-%m-%d %H:%M')} UTC", styles["Normal"]))
    elements.append(Spacer(1, 12))

    summary_rows = [
        ["Metric", "Value", "Metric", "Value"],
        ["Total Plants", str(report["total_plants"]), "Plants Inspected", str(report["plants_inspected"])],
        ["Plants Irrigated", str(report["plants_irrigated"]), "No Irrigation Required", str(report["plants_no_irrigation_required"])],
        ["Failed Operations", str(report["failed_irrigation_operations"]), "Water Consumed (L)", f"{report['total_water_consumed_liters']:.2f} L"],
        ["Avg Moisture (%)", f"{report['avg_soil_moisture']:.1f}%" if report["avg_soil_moisture"] is not None else "N/A",
         "Avg Temperature (C)", f"{report['avg_soil_temperature']:.1f} C" if report["avg_soil_temperature"] is not None else "N/A"],
    ]
    sum_table = Table(summary_rows, colWidths=[125, 115, 135, 115])
    sum_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14532D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(sum_table)
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("<b>Plant-Level Inspection & Irrigation Details (First 60 rows)</b>", styles["Heading2"]))
    plant_rows = [["Plant ID", "Status", "Irrig.", "Failed", "Moisture", "Water (mL)", "Type"]]
    for row in report["plants_table"][:60]:
        plant_rows.append([
            row["plant_code"],
            row["status"],
            str(row["irrigations"]),
            str(row["failed_irrigations"]),
            f"{row['latest_moisture']:.1f}%" if row["latest_moisture"] is not None else "N/A",
            f"{row['water_consumed_ml']:.0f}",
            row["water_amount_type"],
        ])
    pt = Table(plant_rows, colWidths=[80, 90, 45, 45, 65, 75, 80])
    pt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14532D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(pt)

    doc.build(elements)
    return buf.getvalue()
