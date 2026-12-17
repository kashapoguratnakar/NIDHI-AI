"""Audit logging helper that persists security events with secret scrubbing."""

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog

_BLOCKED_KEYS = {"password", "plain_password", "hashed_password", "token", "secret", "api_key"}


def _sanitize_details(details: dict[str, Any] | None) -> str | None:
    if not details:
        return None
    sanitized = {
        k: ("[REDACTED]" if k.lower() in _BLOCKED_KEYS else v)
        for k, v in details.items()
    }
    return json.dumps(sanitized, default=str)


async def record_audit_log(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    user_id: str | None = None,
    company_id: str | None = None,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Insert an audit log record into the current transaction."""
    entry = AuditLog(
        company_id=company_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=_sanitize_details(details),
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
