"""Registrar clearance reports in CSV, JSON, and XML with masked student IDs (R10, R16)."""
import csv
import io
import json
import xml.etree.ElementTree as ET

from .clearance import OFFICE_CODES, list_clearances, summarize
from .students import utc_now

REPORT_FORMATS = ("csv", "json", "xml")
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def mask_student_id(student_id):
    """Mask the middle digits of a student number for public/posted reports (R16).

    Example: '2026-12345' -> '2026-***45'.
    """
    year, sep, number = student_id.partition("-")
    if sep and len(number) >= 2:
        return f"{year}-{'*' * (len(number) - 2)}{number[-2:]}"
    if len(student_id) > 2:
        return f"{'*' * (len(student_id) - 2)}{student_id[-2:]}"
    return "*" * len(student_id)


def _safe_csv_cell(value):
    """Prevent spreadsheet formula injection when CSV reports are opened in Excel/Calc."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(CSV_FORMULA_PREFIXES):
        return "'" + text
    return text


def build_registrar_report(conn, status=None, masked=True, generated_at=None):
    """Collect student clearance rows and summary counts for the Registrar report."""
    clearances = list_clearances(conn, overall=status)
    summary = summarize(clearances)
    generated_at = generated_at or utc_now()

    rows = []
    for item in clearances:
        office_map = {office["office_code"]: office for office in item["offices"]}
        hold_offices = [hold["office_name"] for hold in item["holds"]]
        rows.append({
            "student_id": mask_student_id(item["student_id"]) if masked else item["student_id"],
            "name": item["name"],
            "program_code": item["program_code"],
            "year_level": item["year_level"],
            "registrar_status": item["registrar_status"],
            "overall_status": item["overall_status"],
            "library_status": office_map["LIBRARY"]["status"],
            "accounting_status": office_map["ACCOUNTING"]["status"],
            "student_affairs_status": office_map["STUDENT_AFFAIRS"]["status"],
            "hold_count": len(item["holds"]),
            "hold_offices": hold_offices,
        })

    return {
        "report": "DNSC e-Clearance Hub - Registrar Clearance Report",
        "generated_at": generated_at,
        "masked": masked,
        "filter_status": status,
        "summary": summary,
        "total": len(rows),
        "students": rows,
    }


def render_csv(report):
    """Serialize the Registrar report as UTF-8 CSV."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([
        "student_id",
        "name",
        "program_code",
        "year_level",
        "registrar_status",
        "overall_status",
        "library_status",
        "accounting_status",
        "student_affairs_status",
        "hold_count",
        "hold_offices",
    ])
    for row in report["students"]:
        writer.writerow([
            _safe_csv_cell(row["student_id"]),
            _safe_csv_cell(row["name"]),
            _safe_csv_cell(row["program_code"]),
            row["year_level"],
            _safe_csv_cell(row["registrar_status"]),
            _safe_csv_cell(row["overall_status"]),
            _safe_csv_cell(row["library_status"]),
            _safe_csv_cell(row["accounting_status"]),
            _safe_csv_cell(row["student_affairs_status"]),
            row["hold_count"],
            _safe_csv_cell("; ".join(row["hold_offices"])),
        ])
    return output.getvalue()


def render_json(report):
    """Serialize the Registrar report as formatted UTF-8 JSON."""
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def render_xml(report):
    """Serialize the Registrar report as well-formed UTF-8 XML."""
    root = ET.Element(
        "registrar_report",
        {
            "generated_at": report["generated_at"],
            "masked": "true" if report["masked"] else "false",
            "total": str(report["total"]),
        },
    )
    if report["filter_status"]:
        root.set("filter_status", report["filter_status"])

    summary_el = ET.SubElement(root, "summary")
    ET.SubElement(summary_el, "students").text = str(report["summary"]["students"])
    ET.SubElement(summary_el, "cleared").text = str(report["summary"]["cleared"])
    ET.SubElement(summary_el, "hold").text = str(report["summary"]["hold"])
    holds_by_office_el = ET.SubElement(summary_el, "holds_by_office")
    for code in OFFICE_CODES:
        office_count = ET.SubElement(holds_by_office_el, "office", {"code": code})
        office_count.text = str(report["summary"]["holds_by_office"][code])

    students_el = ET.SubElement(root, "students")
    for row in report["students"]:
        student_el = ET.SubElement(students_el, "student")
        ET.SubElement(student_el, "student_id").text = row["student_id"]
        ET.SubElement(student_el, "name").text = row["name"]
        ET.SubElement(student_el, "program_code").text = row["program_code"]
        ET.SubElement(student_el, "year_level").text = str(row["year_level"])
        ET.SubElement(student_el, "registrar_status").text = row["registrar_status"]
        ET.SubElement(student_el, "overall_status").text = row["overall_status"]
        ET.SubElement(student_el, "hold_count").text = str(row["hold_count"])

        offices_el = ET.SubElement(student_el, "offices")
        ET.SubElement(offices_el, "office", {"code": "LIBRARY"}).text = row["library_status"]
        ET.SubElement(offices_el, "office", {"code": "ACCOUNTING"}).text = row["accounting_status"]
        ET.SubElement(offices_el, "office", {"code": "STUDENT_AFFAIRS"}).text = row["student_affairs_status"]

        hold_offices_el = ET.SubElement(student_el, "hold_offices")
        for office_name in row["hold_offices"]:
            ET.SubElement(hold_offices_el, "office_name").text = office_name

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def render_registrar_report(conn, fmt="csv", status=None, masked=True, generated_at=None):
    """Build and render the Registrar report in csv, json, or xml. Returns (body_text, mimetype, filename)."""
    if fmt not in REPORT_FORMATS:
        raise ValueError(f"format must be one of {REPORT_FORMATS}")
    report = build_registrar_report(conn, status=status, masked=masked, generated_at=generated_at)
    date_part = report["generated_at"][:10]
    suffix = "masked" if masked else "full"
    filename = f"registrar_clearance_{suffix}_{date_part}.{fmt}"

    if fmt == "csv":
        return render_csv(report), "text/csv; charset=utf-8", filename
    if fmt == "json":
        return render_json(report), "application/json; charset=utf-8", filename
    return render_xml(report), "application/xml; charset=utf-8", filename