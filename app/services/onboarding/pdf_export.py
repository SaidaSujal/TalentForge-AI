"""
TalentForge AI — Onboarding Plan PDF Export Utility (Subphase 5.4)
==================================================================
Pure in-memory deterministic PDF renderer using ReportLab.
Never writes temp files to disk and never accesses Employee.salary.
"""

from __future__ import annotations

import io
from textwrap import wrap
from typing import Any, List, Sequence

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from app.db.models.employee import Employee
from app.db.models.onboarding_plan import OnboardingPlan
from app.db.models.onboarding_task import OnboardingTask


def _sanitize_pdf_text(text: Any) -> str:
    """Strip non-printable control characters so ReportLab renders safely."""
    raw = str(text or "")
    return "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw).strip()


def _draw_wrapped_lines(
    pdf: Canvas,
    lines: Sequence[str],
    y_pos: int,
    left: int = 54,
    max_chars: int = 88,
) -> int:
    """Draw wrapped lines with automatic page breaks and advisory footer."""
    for raw_line in lines:
        wrapped = wrap(_sanitize_pdf_text(raw_line), width=max_chars) or [""]
        for segment in wrapped:
            if y_pos < 72:
                pdf.setFont("Helvetica-Oblique", 8)
                pdf.drawString(
                    left,
                    40,
                    "Advisory HR Output - Human Review Required",
                )
                pdf.showPage()
                pdf.setFont("Helvetica", 10)
                y_pos = 740
            pdf.drawString(left, y_pos, segment)
            y_pos -= 14
    return y_pos


def build_onboarding_pdf_bytes(
    plan: OnboardingPlan,
    employee: Employee,
    tasks: Sequence[OnboardingTask],
) -> bytes:
    """Render an in-memory PDF summary of an employee's onboarding plan."""
    buffer = io.BytesIO()
    pdf = Canvas(buffer, pagesize=LETTER)
    pdf.setTitle("TalentForge AI - Advisory Onboarding Plan")

    left = 54
    y = 750

    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(left, y, "TalentForge AI - Onboarding Plan")
    y -= 18

    pdf.setFont("Helvetica-Oblique", 9)
    pdf.drawString(
        left,
        y,
        "Advisory HR Output - Human Review Required Before Distribution",
    )
    y -= 22

    full_name = _sanitize_pdf_text(f"{employee.first_name} {employee.last_name}")
    plan_data = plan.plan_data_json or {}
    meta_lines: List[str] = [
        f"Employee: {full_name}",
        f"Role: {_sanitize_pdf_text(plan_data.get('role') or employee.role)}",
        f"Department: {_sanitize_pdf_text(plan_data.get('department') or employee.department)}",
        f"Start Date: {_sanitize_pdf_text(plan_data.get('start_date') or employee.hire_date or 'TBD')}",
        f"Status: {plan.status.value} | Progress: {plan.progress_percent}%",
    ]
    if plan_data.get("manager"):
        meta_lines.append(f"Manager: {_sanitize_pdf_text(plan_data.get('manager'))}")

    pdf.setFont("Helvetica", 10)
    y = _draw_wrapped_lines(pdf, meta_lines, y, left=left)
    y -= 8

    sections = [
        ("Day 1 Schedule", plan_data.get("day_1_schedule", [])),
        ("Week 1 Tasks", plan_data.get("week_1_tasks", [])),
        ("Month 1 Roadmap", plan_data.get("month_1_roadmap", [])),
        ("30-Day Checklist", plan_data.get("checklist_30_days", [])),
        ("60-Day Checklist", plan_data.get("checklist_60_days", [])),
        ("90-Day Checklist", plan_data.get("checklist_90_days", [])),
        ("Document Checklist", plan_data.get("document_checklist", [])),
        ("Tools & Access Checklist", plan_data.get("tools_access_checklist", [])),
        ("People to Meet", plan_data.get("people_to_meet", [])),
        ("Manager Guidance", plan_data.get("manager_guidance", [])),
    ]

    for heading, items in sections:
        if not items:
            continue
        if y < 96:
            pdf.showPage()
            y = 740
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(left, y, heading)
        y -= 15
        pdf.setFont("Helvetica", 10)
        bullet_lines = [f"- {_sanitize_pdf_text(item)}" for item in items]
        y = _draw_wrapped_lines(pdf, bullet_lines, y, left=left)
        y -= 6

    if tasks:
        if y < 96:
            pdf.showPage()
            y = 740
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(left, y, "Tracked Checklist Tasks")
        y -= 15
        pdf.setFont("Helvetica", 10)
        task_lines = [
            f"[{t.status.value.upper()}] ({t.category.value}) {t.title}"
            + (f" - Due: {t.due_date.isoformat()}" if t.due_date else "")
            for t in tasks
        ]
        y = _draw_wrapped_lines(pdf, task_lines, y, left=left)

    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawString(left, 40, "Advisory HR Output - Human Review Required")
    pdf.save()
    return buffer.getvalue()
