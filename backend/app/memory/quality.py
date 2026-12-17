
"""Memory quality, secret detection, and conversation filtering."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any


_SECRET_PATTERNS = [
    re.compile(r"\bgsk_[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{10,}"),
    re.compile(
        r"(?i)\b(password|passwd|secret|api_key|access_token)"
        r"\s*[:=]\s*[^\s,;]{4,}"
    ),
]

_TRIVIAL_MESSAGES = {
    "hi",
    "hello",
    "hey",
    "thanks",
    "thank you",
    "ok",
    "okay",
    "good morning",
    "good night",
}

_BUSINESS_SIGNAL_KEYWORDS = (
    "incident",
    "outage",
    "error",
    "payment",
    "invoice",
    "revenue",
    "churn",
    "customer",
    "cloud cost",
    "expense",
    "bug",
    "resolved",
    "decision",
    "approved",
    "action completed",
    "compliance",
    "license",
    "pricing",
    "workflow",
    "root cause",
    "business impact",
    "margin",
    "renewal",
)


@dataclass(frozen=True)
class MemoryCandidate:
    """A candidate business experience for long-term memory."""

    should_store: bool
    content: str | None = None
    reason: str = "not_eligible"
    source_type: str = "conversation"
    fact_status: str = "reported_experience"
    document_id: str | None = None
    metadata: dict[str, str] | None = None


def contains_sensitive_secret(text: str) -> bool:
    """Return True if text appears to contain credentials or tokens."""
    if not text:
        return False

    return any(pattern.search(text) for pattern in _SECRET_PATTERNS)


def scrub_sensitive_text(text: str) -> str:
    """Replace detected credentials with a redaction marker."""
    if not text:
        return ""

    cleaned = text

    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)

    return cleaned


def compute_content_hash(content: str) -> str:
    """Return a stable SHA-256 hash for content."""
    normalized = " ".join(content.strip().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def evaluate_conversation_memory(
    *,
    company_id: str,
    conversation_id: str,
    user_message: str,
    assistant_response: str,
    mock_mode: bool = False,
    tool_results: list[dict[str, Any]] | None = None,
) -> MemoryCandidate:
    """Decide whether a conversation contains useful business experience.

    This function deliberately avoids storing ordinary assistant advice
    as a verified business fact.
    """

    if mock_mode:
        return MemoryCandidate(
            should_store=False,
            reason="mock_mode",
        )

    if not company_id or not conversation_id:
        return MemoryCandidate(
            should_store=False,
            reason="missing_company_or_conversation",
        )

    user_text = (user_message or "").strip()
    assistant_text = (assistant_response or "").strip()

    if len(user_text) < 15:
        return MemoryCandidate(
            should_store=False,
            reason="message_too_short",
        )

    if user_text.lower() in _TRIVIAL_MESSAGES:
        return MemoryCandidate(
            should_store=False,
            reason="trivial_message",
        )

    if contains_sensitive_secret(user_text):
        return MemoryCandidate(
            should_store=False,
            reason="user_message_contains_secret",
        )

    if contains_sensitive_secret(assistant_text):
        return MemoryCandidate(
            should_store=False,
            reason="assistant_response_contains_secret",
        )

    combined = f"{user_text}\n{assistant_text}".lower()

    has_business_signal = any(
        keyword in combined
        for keyword in _BUSINESS_SIGNAL_KEYWORDS
    )

    if not has_business_signal:
        return MemoryCandidate(
            should_store=False,
            reason="no_business_signal",
        )

    # Only successful tool results can support an operational outcome.
    successful_tools = [
        item
        for item in (tool_results or [])
        if isinstance(item, dict)
        and item.get("status") in ("success", "completed")
    ]

    if successful_tools:
        fact_status = "tool_reported_outcome"
    else:
        fact_status = "reported_experience"

    # Preserve the distinction between user-reported information
    # and an independently verified business outcome.
    content = (
        "Company business experience (not independently verified).\n"
        f"User-reported context: {user_text}\n"
        f"Assistant discussion: {assistant_text[:2000]}\n"
        f"Tool evidence count: {len(successful_tools)}"
    )

    content = scrub_sensitive_text(content)
    digest = compute_content_hash(content)

    return MemoryCandidate(
        should_store=True,
        content=content,
        reason="business_signal_detected",
        source_type="conversation",
        fact_status=fact_status,
        document_id=f"nidhi-{company_id[:8]}-{digest[:16]}",
        metadata={
            "company_id": company_id,
            "conversation_id": conversation_id,
            "content_hash": digest,
        },
    )
