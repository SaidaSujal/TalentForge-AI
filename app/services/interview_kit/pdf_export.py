"""
TalentForge AI — Interview Kit PDF Export Utility (Subphase 5.8)
================================================================
Pure in-memory deterministic PDF renderer using ReportLab.
Never writes temp files to disk and enforces approval-status banners.
"""

from __future__ import annotations

import io
from textwrap import wrap
from typing import Sequence

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from app.core.errors import ValidationFailedError
from app.db.models.interview_kit import ApprovalStatus, InterviewKit


def _sanitize_pdf_text(text: object) -> str:
    """Strip non-printable control characters so ReportLab renders ASCII-safely."""
    raw = str(text or "")
    return "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw).strip()


def _draw_wrapped_lines(
    pdf: Canvas,
    lines: Sequence[str],
    y_pos: int,
    left: int = 54,
    max_chars: int = 86,
    footer_text: str = "Advisory HR Output - Human Review Required",
) -> int:
    """Draw wrapped lines with automatic page breaks and advisory footer."""
    for raw_line in lines:
        wrapped = wrap(_sanitize_pdf_text(raw_line), width=max_chars) or [""]
        for segment in wrapped:
            if y_pos < 72:
                pdf.setFont("Helvetica-Oblique", 8)
                pdf.drawString(left, 40, footer_text)
                pdf.showPage()
                pdf.setFont("Helvetica", 10)
                y_pos = 740
            pdf.drawString(left, y_pos, segment)
            y_pos -= 14
    return y_pos


def build_interview_kit_pdf_bytes(kit: InterviewKit) -> bytes:
    """
    Render an in-memory PDF for an InterviewKit.
    Blocks export of REJECTED kits; stamps PENDING kits as DRAFT.
    """
    if kit.approval_status == ApprovalStatus.REJECTED:
        raise ValidationFailedError(
            "Rejected interview kits cannot be exported.",
            user_message="Rejected interview kits cannot be exported for interview use.",
        )

    is_draft = kit.approval_status == ApprovalStatus.PENDING
    status_banner = (
        "DRAFT - HUMAN REVIEW REQUIRED (UNAPPROVED)"
        if is_draft
        else "APPROVED FOR INTERVIEW USE (HUMAN-REVIEWED)"
    )
    footer_text = (
        "DRAFT - HUMAN REVIEW REQUIRED | Advisory Aid Only"
        if is_draft
        else "Approved Interview Kit - Advisory Human-Review Aid Only"
    )

    buffer = io.BytesIO()
    pdf = Canvas(buffer, pagesize=LETTER)
    pdf.setTitle(f"Interview Kit - {_sanitize_pdf_text(kit.job_role)}")

    y = 750
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(
        54, y, f"TalentForge AI - Interview Kit: {_sanitize_pdf_text(kit.job_role)}"
    )
    y -= 18
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(54, y, f"Status: {status_banner}")
    y -= 18

    pdf.setFont("Helvetica", 10)
    skills = (kit.key_skills or {}).get("skills", [])
    header_lines = [
        f"Department: {kit.department} | Level: {kit.experience_level.value} | Duration: {kit.duration_minutes} mins | Version: v{kit.version_number or 1}",
        f"Key Skills: {', '.join(str(s) for s in skills)}",
        "",
    ]
    y = _draw_wrapped_lines(pdf, header_lines, y, footer_text=footer_text)

    structure = kit.interview_structure or {}
    phases = structure.get("phases", [])
    if phases:
        phase_lines = ["Interview Structure:"]
        for phase in phases:
            phase_lines.append(f"  - {phase.get('phase')}: {phase.get('minutes')} min")
        phase_lines.append("")
        y = _draw_wrapped_lines(pdf, phase_lines, y, footer_text=footer_text)

    questions = (kit.question_bank or {}).get("questions", [])
    q_lines = [f"Question Bank ({len(questions)} questions):"]
    for idx, q in enumerate(questions, start=1):
        q_lines.append(
            f"{idx}. [{q.get('category', 'general')}/{q.get('difficulty', 'n/a')}] "
            f"({q.get('target_skill', '')}) {q.get('question', '')}"
        )
        rubric = q.get("evaluation_rubric", "")
        if rubric:
            q_lines.append(f"   Rubric Guidance: {rubric}")
    q_lines.append("")
    y = _draw_wrapped_lines(pdf, q_lines, y, footer_text=footer_text)

    if kit.panel_guide:
        panel_lines = ["Panel Guide:"] + kit.panel_guide.splitlines() + [""]
        y = _draw_wrapped_lines(pdf, panel_lines, y, footer_text=footer_text)

    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawString(54, 40, footer_text)
    pdf.save()
    return buffer.getvalue()
