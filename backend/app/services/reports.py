from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import settings

NAVY = "0F2942"
TEAL = "0F766E"
LIGHT_BG = "F1F5F9"
DANGER_BG = "FEE2E2"
DANGER_TXT = "991B1B"


def _now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _style_excel_header(ws, row_idx: int, num_cols: int) -> None:
    fill = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
    font = Font(color="FFFFFF", bold=True, size=10)
    for c in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _autosize_columns(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = min(len(val), 48)
        ws.column_dimensions[col_letter].width = max(12, max_len + 3)


def make_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def build_subject_template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Animals_Template"
    headers = [
        "animal_id",
        "species",
        "strain",
        "sex",
        "age_value",
        "age_unit",
        "baseline_weight_g",
        "cage_number",
        "acclimatization_date",
        "health_status",
        "remarks",
    ]
    ws.append(headers)
    _style_excel_header(ws, 1, len(headers))
    sample_rows = [
        ["RAT-001", "Rat", "Wistar", "Male", 8, "weeks", 182.4, "C-01", "2026-12-01", "Healthy", "Example row — replace with real IDs"],
        ["RAT-002", "Rat", "Wistar", "Male", 8, "weeks", 178.9, "C-01", "2026-12-01", "Healthy", ""],
        ["RAT-003", "Rat", "Wistar", "Female", 8, "weeks", 164.2, "C-02", "2026-12-01", "Healthy", ""],
    ]
    for r in sample_rows:
        ws.append(r)
    _autosize_columns(ws)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_dosing_worksheet_xlsx(
    *,
    project_title: str,
    researcher_name: str,
    group_name: str,
    summary: dict[str, Any],
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Daily_Dosing_Worksheet"

    ws.append([f"{settings.APP_NAME} v{settings.APP_VERSION} — Daily Dosing Worksheet"])
    ws["A1"].font = Font(size=14, bold=True, color=NAVY)
    ws.append(["Project", project_title, "Researcher", researcher_name])
    ws.append(["Group", group_name, "Generated", _now_str()])
    ws.append(["Drug / Extract", summary["drug_name"], "Route", summary["route"]])
    ws.append([
        "Prescribed Dose",
        f"{summary['prescribed_dose']} {summary['dose_unit']}",
        "Concentration",
        f"{summary['concentration']} {summary['concentration_unit']}",
    ])
    ws.append(["Vehicle", summary["vehicle_type"], "Approval Status", summary["approval_status"]])
    if summary["safety_warning"]:
        ws.cell(row=6, column=4).fill = PatternFill(start_color=DANGER_BG, end_color=DANGER_BG, fill_type="solid")
        ws.cell(row=6, column=4).font = Font(bold=True, color=DANGER_TXT)
    ws.append([
        "Frequency",
        f"{summary['frequency_per_day']}× / day",
        "Duration",
        f"{summary['duration_days']} days (Overage: {summary['overage_percent']}%)",
    ])
    ws.append(["Configured Max Vol", f"{summary['max_volume_ml_per_kg']} mL/kg", "Min Required Conc.", f"{summary['min_concentration_required_mg_per_ml']} mg/mL"])
    ws.append(["Disclaimer", summary["safety_disclaimer"]])
    ws.append([])

    headers = [
        "Animal ID",
        "Blinded Code",
        "Cage",
        "Body Weight (g)",
        "Body Weight (kg)",
        "Dose / Admin (mg)",
        "Total Drug Today / Animal (mg)",
        "Cumulative Actual / Animal (mg)",
        "Admin Volume (mL)",
        "Admin Volume (µL)",
        "Max Allowed (mL)",
        "% of Limit",
        "Status",
        "Administered By / Sign",
    ]
    header_row = 11
    ws.append(headers)
    _style_excel_header(ws, header_row, len(headers))

    for item in summary["animal_doses"]:
        status_txt = "Dose-Only" if summary.get("dose_only_mode") else ("EXCEEDS LIMIT" if item["exceeds_limit"] else "OK")
        ws.append([
            item["animal_id"],
            item.get("blinded_code") or "—",
            item.get("cage_number") or "—",
            item["body_weight_g"],
            item["body_weight_kg"],
            item["drug_dose_mg"],
            item.get("drug_today_mg", item["drug_dose_mg"]),
            item.get("drug_cumulative_mg", item["drug_dose_mg"]),
            item["admin_volume_ml"],
            item["admin_volume_ul"],
            item["max_allowable_volume_ml"],
            item["volume_percent_of_limit"],
            status_txt,
            "",
        ])
        if item["exceeds_limit"]:
            r_idx = ws.max_row
            for c in range(1, len(headers) + 1):
                ws.cell(row=r_idx, column=c).fill = PatternFill(start_color=DANGER_BG, end_color=DANGER_BG, fill_type="solid")
                ws.cell(row=r_idx, column=c).font = Font(color=DANGER_TXT, bold=(c == 13))

    totals = summary["totals"]
    ws.append([])
    ws.append(["Group Totals (Without Overage)", "Value", "With Overage", f"{summary['overage_percent']}%"])
    _style_excel_header(ws, ws.max_row, 4)
    ws.append(["Total Drug Today / Group (mg)", totals["drug_per_day_mg"], "mg", totals["drug_per_day_with_overage_mg"]])
    ws.append(["Avg Drug Today / Animal (mg)", totals.get("drug_today_avg_per_animal_mg", 0), "mg", ""])
    ws.append([f"Total Cumulative / Group ({totals.get('logged_weigh_in_days', 1)} weigh-in day(s))", totals.get("drug_cumulative_group_mg", totals["drug_per_day_mg"]), "mg", totals.get("drug_cumulative_group_with_overage_mg", totals["drug_per_day_with_overage_mg"])])
    ws.append(["Drug per Administration (mg)", totals["drug_per_admin_mg"], "mg", totals["drug_per_admin_with_overage_mg"]])
    ws.append(["Est. Total Study Drug (mg)", totals["drug_total_study_mg"], "mg", totals["drug_total_study_with_overage_mg"]])
    ws.append(["Volume per Administration (mL)", totals["volume_per_admin_ml"], "mL", totals["volume_per_admin_with_overage_ml"]])
    ws.append(["Total Study Volume (mL)", totals["volume_total_study_ml"], "mL", totals["volume_total_study_with_overage_ml"]])

    _autosize_columns(ws)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _pdf_header_elements(title: str, subtitle: str, meta_rows: list[list[str]]) -> list[Any]:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PreLabTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor(f"#{NAVY}"),
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "PreLabSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor(f"#{TEAL}"),
        spaceAfter=8,
    )
    elems: list[Any] = [
        Paragraph(f"{settings.APP_NAME} v{settings.APP_VERSION} — {title}", title_style),
        Paragraph(subtitle, sub_style),
    ]
    if meta_rows:
        t = Table(meta_rows, colWidths=[38 * mm, 65 * mm, 35 * mm, 52 * mm])
        t.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(f"#{LIGHT_BG}")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(f"#{LIGHT_BG}")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        elems.extend([t, Spacer(1, 5 * mm)])
    return elems


def build_dosing_worksheet_pdf(
    *,
    project_title: str,
    researcher_name: str,
    group_name: str,
    summary: dict[str, Any],
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )
    styles = getSampleStyleSheet()
    meta = [
        ["Project", project_title, "Researcher", researcher_name],
        ["Group", group_name, "Generated", _now_str()],
        ["Drug / Extract", summary["drug_name"], "Route / Vehicle", f"{summary['route']} | {summary['vehicle_type']}"],
        ["Dose / Conc.", f"{summary['prescribed_dose']} {summary['dose_unit']} @ {summary['concentration']} {summary['concentration_unit']}", "Approval Status", summary["approval_status"]],
        ["Regimen", f"{summary['frequency_per_day']}×/day for {summary['duration_days']} days", "Volume Limit", f"{summary['max_volume_ml_per_kg']} mL/kg (Min C: {summary['min_concentration_required_mg_per_ml']} mg/mL)"],
    ]
    elements = _pdf_header_elements("Daily Dosing Worksheet", settings.APP_TAGLINE, meta)

    if summary["safety_warning"]:
        warn_style = ParagraphStyle(
            "Warn",
            parent=styles["Normal"],
            fontSize=9,
            textColor=colors.HexColor(f"#{DANGER_TXT}"),
            backColor=colors.HexColor(f"#{DANGER_BG}"),
            borderPadding=6,
        )
        flagged = ", ".join(f["animal_id"] for f in summary["flagged_animals"])
        elements.append(
            Paragraph(
                f"<b>SAFETY WARNING — NOT APPROVED FOR ADMINISTRATION:</b> "
                f"Calculated volume exceeds {summary['max_volume_ml_per_kg']} mL/kg for: {flagged}. "
                f"Minimum required concentration: {summary['min_concentration_required_mg_per_ml']} mg/mL.",
                warn_style,
            )
        )
        elements.append(Spacer(1, 4 * mm))

    headers = ["Animal ID", "Blinded Code", "Cage", "BW (g)", "Dose (mg)", "Vol (mL)", "Vol (µL)", "Max Vol (mL)", "% Limit", "Status", "Time / Initials"]
    data = [headers]
    row_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{NAVY}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ALIGN", (3, 1), (9, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]
    for idx, item in enumerate(summary["animal_doses"], start=1):
        data.append([
            item["animal_id"],
            item.get("blinded_code") or "—",
            item.get("cage_number") or "—",
            f"{item['body_weight_g']:.2f}",
            f"{item['drug_dose_mg']:.4f}",
            f"{item['admin_volume_ml']:.4f}",
            f"{item['admin_volume_ul']:.1f}",
            f"{item['max_allowable_volume_ml']:.4f}",
            f"{item['volume_percent_of_limit']:.1f}%",
            "EXCEEDS LIMIT" if item["exceeds_limit"] else "OK",
            "",
        ])
        if item["exceeds_limit"]:
            row_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor(f"#{DANGER_BG}")))
            row_styles.append(("TEXTCOLOR", (0, idx), (-1, idx), colors.HexColor(f"#{DANGER_TXT}")))

    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle(row_styles))
    elements.append(table)
    elements.append(Spacer(1, 4 * mm))

    totals = summary["totals"]
    t_data = [
        ["Metric", "Base Requirement", f"With {summary['overage_percent']}% Overage"],
        ["Drug per administration (mg)", f"{totals['drug_per_admin_mg']:.4f}", f"{totals['drug_per_admin_with_overage_mg']:.4f}"],
        ["Drug per day (mg)", f"{totals['drug_per_day_mg']:.4f}", f"{totals['drug_per_day_with_overage_mg']:.4f}"],
        ["Total study drug (mg)", f"{totals['drug_total_study_mg']:.4f}", f"{totals['drug_total_study_with_overage_mg']:.4f}"],
        ["Volume per administration (mL)", f"{totals['volume_per_admin_ml']:.4f}", f"{totals['volume_per_admin_with_overage_ml']:.4f}"],
        ["Total study volume (mL)", f"{totals['volume_total_study_ml']:.4f}", f"{totals['volume_total_study_with_overage_ml']:.4f}"],
    ]
    tt = Table(t_data, colWidths=[80 * mm, 45 * mm, 50 * mm])
    tt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{TEAL}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
    ]))
    elements.append(tt)
    elements.append(Spacer(1, 4 * mm))
    elements.append(Paragraph(f"<i>Disclaimer: {summary['safety_disclaimer']}</i>", ParagraphStyle("Disc", parent=styles["Normal"], fontSize=7, textColor=colors.HexColor("#475569"))))
    doc.build(elements)
    return buf.getvalue()


def build_cage_cards_pdf(
    *,
    project_title: str,
    iaec_ref: str | None,
    pi_name: str,
    allocations: list[dict[str, Any]],
) -> bytes:
    """Generate printable coded cage cards (strictly blinded — never shows actual treatment group names)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=10 * mm, bottomMargin=10 * mm)
    styles = getSampleStyleSheet()
    elements: list[Any] = [
        Paragraph(f"{settings.APP_NAME} v{settings.APP_VERSION} — Blinded Cage Cards", styles["Heading2"]),
        Paragraph(f"Project: {project_title} | Generated: {_now_str()} | <b>Keep actual treatment decode key secured separately.</b>", styles["Normal"]),
        Spacer(1, 4 * mm),
    ]

    # Group cards into 2-column printable grid
    cards = []
    for row in allocations:
        card_text = (
            f"<b>BLINDED CODE: {row['blinded_animal_code']}</b><br/>"
            f"Group Code: <b>{row['blinded_group_code']}</b><br/>"
            f"Cage: {row.get('cage_number') or 'Unassigned'} | Sex: {row.get('sex') or '—'}<br/>"
            f"IAEC Ref: {iaec_ref or 'Pending / Not Entered'}<br/>"
            f"PI: {pi_name}<br/>"
            f"Study: {project_title[:42]}"
        )
        cards.append(Paragraph(card_text, ParagraphStyle("Card", parent=styles["Normal"], fontSize=8.5, leading=12)))

    grid_rows = []
    for i in range(0, len(cards), 2):
        left = cards[i]
        right = cards[i + 1] if i + 1 < len(cards) else ""
        grid_rows.append([left, right])

    if grid_rows:
        t = Table(grid_rows, colWidths=[92 * mm, 92 * mm], rowHeights=36 * mm)
        t.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(f"#{NAVY}")),
            ("INNERGRID", (0, 0), (-1, -1), 0.75, colors.HexColor("#94A3B8")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ]))
        elements.append(t)

    doc.build(elements)
    return buf.getvalue()


def build_sample_size_pdf(
    *,
    project_title: str,
    researcher_name: str,
    calc_title: str,
    result: dict[str, Any],
    justification_text: str | None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    meta = [
        ["Project", project_title, "Researcher", researcher_name],
        ["Calculation", calc_title, "Generated", _now_str()],
        ["Statistical Test", result["test_label"], "Mode", result["mode"].replace("_", " ").title()],
        ["Effect Metric", f"{result['effect_metric']} = {result['effect_size_used']}", "α / Power", f"α = {result['alpha']} | Target = {result['target_power']}"],
    ]
    elements = _pdf_header_elements("Sample Size & Power Report", "Exact noncentral t/F statistical calculation report", meta)

    res_table = Table([
        ["Output Parameter", "Value"],
        ["Minimum Sample Size per Group / Cell", str(result["min_sample_size_per_group"])],
        ["Total Experimental Units (Unadjusted)", str(result["total_experimental_units"])],
        ["Total Animals Required (Unadjusted)", str(result["total_animals_required"]) if result.get("total_animals_required") is not None else "N/A (custom unit)"],
        ["Attrition Rate Applied", f"{round(result['attrition_rate']*100, 1)}%"],
        ["Attrition-Adjusted per Group / Cell", str(result["attrition_adjusted_per_group"])],
        ["Attrition-Adjusted Total Units", str(result["attrition_adjusted_total_units"])],
        ["Achieved Statistical Power", f"{round(result['achieved_power']*100, 2)}%"],
        ["Degrees of Freedom", str(result["degrees_of_freedom"])],
        ["Formula", result["formula"]],
    ], colWidths=[75 * mm, 107 * mm])
    res_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{NAVY}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.extend([res_table, Spacer(1, 5 * mm)])

    elements.append(Paragraph("<b>Assumptions & Limitations</b>", styles["Heading4"]))
    for a in result.get("assumptions", []):
        elements.append(Paragraph(f"• {a}", ParagraphStyle("Li", parent=styles["Normal"], fontSize=8, leftIndent=8)))
    for lim in result.get("limitations", []):
        elements.append(Paragraph(f"◦ <i>Limitation:</i> {lim}", ParagraphStyle("Li2", parent=styles["Normal"], fontSize=8, leftIndent=8)))

    if justification_text:
        elements.append(Spacer(1, 5 * mm))
        elements.append(Paragraph("<b>IAEC/IACUC Justification Draft</b>", styles["Heading4"]))
        for para in justification_text.split("\n\n"):
            elements.append(Paragraph(para.replace("\n", "<br/>"), ParagraphStyle("Just", parent=styles["Normal"], fontSize=8.5, leading=12, spaceAfter=4)))

    doc.build(elements)
    return buf.getvalue()


def build_behavioral_export_xlsx(long_rows: list[dict[str, Any]], wide_rows: list[dict[str, Any]]) -> bytes:
    wb = Workbook()
    ws_long = wb.active
    ws_long.title = "Events_Long_Format"
    long_headers = [
        "session_code", "assay_name", "animal_id", "blinded_animal_code", "blinded_group_code",
        "event_key", "event_label", "event_type", "start_time_sec", "end_time_sec",
        "duration_sec", "total_observation_sec", "is_original", "is_deleted", "correction_note",
    ]
    ws_long.append(long_headers)
    _style_excel_header(ws_long, 1, len(long_headers))
    for r in long_rows:
        ws_long.append([r.get(h, "") for h in long_headers])
    _autosize_columns(ws_long)

    ws_wide = wb.create_sheet("Summary_Wide_Format")
    if wide_rows:
        wide_headers = list(wide_rows[0].keys())
        ws_wide.append(wide_headers)
        _style_excel_header(ws_wide, 1, len(wide_headers))
        for r in wide_rows:
            ws_wide.append([r.get(h, "") for h in wide_headers])
        _autosize_columns(ws_wide)
    else:
        ws_wide.append(["No completed behavioral sessions found."])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_consolidated_study_pdf(
    *,
    project: dict[str, Any],
    groups: list[dict[str, Any]],
    subjects: list[dict[str, Any]],
    calcs: list[dict[str, Any]],
    dose_plans: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    audit_count: int,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=13 * mm, rightMargin=13 * mm, topMargin=13 * mm, bottomMargin=13 * mm)
    styles = getSampleStyleSheet()
    demo_tag = " [SIMULATED DEMO DATA]" if project.get("is_demo") else ""
    meta = [
        ["Study Title", f"{project['title']}{demo_tag}", "Generated", _now_str()],
        ["PI", project["pi_name"], "Researcher", project.get("researcher_name") or "—"],
        ["Institution", project.get("institution") or "—", "IAEC Ref", project.get("iaec_reference") or "Pending"],
        ["Status", project.get("status", "Active"), "Audit Events", str(audit_count)],
    ]
    elements = _pdf_header_elements("Consolidated Study Report", settings.APP_TAGLINE, meta)

    if project.get("objectives"):
        elements.append(Paragraph("<b>Study Objectives</b>", styles["Heading4"]))
        elements.append(Paragraph(project["objectives"], ParagraphStyle("Obj", parent=styles["Normal"], fontSize=8.5, spaceAfter=5)))

    elements.append(Paragraph("<b>1. Experimental Groups Summary</b>", styles["Heading4"]))
    g_data = [["Code", "Group Name", "Blinded Code", "Target n", "Enrolled n"]]
    for g in groups:
        enrolled = sum(1 for s in subjects if s.get("group_id") == g["id"])
        g_data.append([g["code"], g["name"], g.get("blinded_code") or "—", str(g["target_sample_size"]), str(enrolled)])
    gt = Table(g_data, colWidths=[24 * mm, 64 * mm, 32 * mm, 26 * mm, 28 * mm])
    gt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{NAVY}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
    ]))
    elements.extend([gt, Spacer(1, 5 * mm)])

    elements.append(Paragraph("<b>2. Module Coverage Summary</b>", styles["Heading4"]))
    m_data = [
        ["Module", "Saved Records"],
        ["Sample Size & Power Calculations", str(len(calcs))],
        ["Registered Animals / Subjects", str(len(subjects))],
        ["Configured Dose Plans", str(len(dose_plans))],
        ["Behavioral Observation Sessions", str(len(sessions))],
        ["Immutable Audit Trail Entries", str(audit_count)],
    ]
    mt = Table(m_data, colWidths=[110 * mm, 64 * mm])
    mt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{TEAL}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
    ]))
    elements.extend([mt, Spacer(1, 5 * mm)])

    elements.append(
        Paragraph(
            f"<i>Data Integrity Statement: Generated by {settings.APP_NAME} v{settings.APP_VERSION}. "
            "System design follows ALCOA+ principles; does not claim formal GLP or regulatory validation. "
            "If this study is marked [SIMULATED DEMO DATA], all records are synthetic examples for evaluation only.</i>",
            ParagraphStyle("Foot", parent=styles["Normal"], fontSize=7.5, textColor=colors.HexColor("#475569")),
        )
    )
    doc.build(elements)
    return buf.getvalue()


def _make_xlsx_bytes(sheets: list[tuple[str, list[str], list[list[Any]]]]) -> bytes:
    """Generic clean styled multi-sheet Excel builder."""
    import re

    wb = Workbook()
    for idx, (raw_title, headers, rows) in enumerate(sheets):
        title = re.sub(r"[:\\/*?\[\]]+", "-", raw_title).strip()[:31] or f"Sheet_{idx + 1}"
        ws = wb.active if idx == 0 else wb.create_sheet(title=title)
        ws.title = title
        ws.append(headers)
        _style_excel_header(ws, 1, len(headers))
        for r in rows:
            ws.append([("" if v is None else v) for v in r])
        _autosize_columns(ws)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_generic_xlsx(sheets: list[tuple[str, list[str], list[list[Any]]]]) -> bytes:
    return _make_xlsx_bytes(sheets)
