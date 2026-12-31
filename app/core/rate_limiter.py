"""
TalentForge AI — Rate Limiting Configuration
=============================================
Uses SlowAPI (a Starlette-compatible rate limiter backed by memory or Redis).

Limits (from AGENT.md §12.4):
  - Public APIs:          20 req/min/IP
  - AI/LLM endpoints:    10 req/min/IP
  - Auth endpoints:       5 req/min/IP
  - Authenticated APIs:  60 req/min/user (applied in Phase 10 with JWT)

Usage in route files:
    from app.core.rate_limiter import limiter, public_limit, ai_limit

    @router.get("/endpoint")
    @limiter.limit(public_limit)
    async def my_endpoint(request: Request):
        ...
"""

from __future__ import annotations

import logging

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

logger = logging.getLogger(__name__)


def get_tenant_user_or_ip_key(request: Request) -> str:
    """
    Composite rate-limit key combining server-resolved tenant/user context and source IP.
    Never trusts client-supplied tenant headers. Falls back to demo context in V1.
    """
    ip = get_remote_address(request) or "unknown"
    user_key = getattr(getattr(request, "state", None), "user_rate_key", None)
    if user_key:
        return f"{user_key}:{ip}"
    return f"{settings.demo_company_id}:{settings.demo_user_id}:{ip}"


# ─── Limiter Instance ─────────────────────────────────────────────────────────
# key_func determines what uniquely identifies a "user" for rate limiting.
# Combines server-side tenant/user context with IP; Phase 10 sets request.state.user_rate_key from JWT.
limiter = Limiter(
    key_func=get_tenant_user_or_ip_key,
    default_limits=[settings.rate_limit_public],
    headers_enabled=True,  # Adds X-RateLimit-* headers to responses
)

# ─── Convenience Limit Strings ────────────────────────────────────────────────
# Use these in @limiter.limit() decorators to avoid magic strings.
public_limit: str = settings.rate_limit_public  # e.g. "20/minute"
ai_limit: str = settings.rate_limit_ai  # e.g. "10/minute"
auth_limit: str = settings.rate_limit_auth  # e.g. "5/minute"
