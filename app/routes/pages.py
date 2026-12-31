"""
TalentForge AI — Server-Rendered HTML Page Routes (Subphase 5.1)
=================================================================
Thin Jinja2 HTML presentation routes for the internal HR SaaS shell.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.security import DemoUser, get_current_user

router = APIRouter(include_in_schema=False)

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


@router.get("/", response_class=RedirectResponse)
async def home_redirect() -> RedirectResponse:
    """Redirect workspace root to the Subphase 5.1 ATS Candidate Pipeline."""
    return RedirectResponse(url="/candidates", status_code=302)


@router.get("/candidates", response_class=HTMLResponse)
async def candidates_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.1 Resume Screening & ATS Pipeline workspace."""
    return templates.TemplateResponse(
        request=request,
        name="candidates.html",
        context={
            "current_user": current_user,
            "active_page": "candidates",
            "page_title": "Resume Screening & ATS Pipeline",
        },
    )


@router.get("/policy-chat", response_class=HTMLResponse)
async def policy_chat_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.2 HR Policy Chatbot & Document Management workspace."""
    return templates.TemplateResponse(
        request=request,
        name="policy_chat.html",
        context={
            "current_user": current_user,
            "active_page": "policy_chat",
            "page_title": "HR Policy Chatbot & Documents",
        },
    )


@router.get("/jobs", response_class=HTMLResponse)
async def jobs_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.3 Job Description Generator workspace."""
    return templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context={
            "current_user": current_user,
            "active_page": "jobs",
            "page_title": "Job Description Generator",
        },
    )


@router.get("/onboarding", response_class=HTMLResponse)
async def onboarding_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.4 Employee Management & Onboarding Plans workspace."""
    return templates.TemplateResponse(
        request=request,
        name="onboarding.html",
        context={
            "current_user": current_user,
            "active_page": "onboarding",
            "page_title": "Employee Onboarding & Directory",
        },
    )


@router.get("/performance", response_class=HTMLResponse)
async def performance_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.5 Performance Reviews workspace."""
    return templates.TemplateResponse(
        request=request,
        name="performance.html",
        context={
            "current_user": current_user,
            "active_page": "performance",
            "page_title": "Performance Reviews",
        },
    )


@router.get("/attrition", response_class=HTMLResponse)
async def attrition_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.6 Attrition Risk & Retention workspace."""
    return templates.TemplateResponse(
        request=request,
        name="attrition.html",
        context={
            "current_user": current_user,
            "active_page": "attrition",
            "page_title": "Attrition Risk & Retention",
        },
    )


@router.get("/learning", response_class=HTMLResponse)
async def learning_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.7 Learning & Training Recommendations workspace."""
    return templates.TemplateResponse(
        request=request,
        name="learning.html",
        context={
            "current_user": current_user,
            "active_page": "learning",
            "page_title": "Learning & Training Recommendations",
        },
    )


@router.get("/interviews", response_class=HTMLResponse)
async def interviews_page(
    request: Request,
    current_user: DemoUser = Depends(get_current_user),
) -> HTMLResponse:
    """Render the Subphase 5.8 Interview Kit Generator workspace."""
    return templates.TemplateResponse(
        request=request,
        name="interviews.html",
        context={
            "current_user": current_user,
            "active_page": "interviews",
            "page_title": "Interview Kit Generator",
        },
    )
