
"""Hindsight long-term memory adapter compatible with hindsight-client==1.3.2.

Company-scoped persistent memory using Retain, Recall, and Reflect.
Operations fail gracefully when the Hindsight server is unavailable.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from hindsight_client import Hindsight

from app.core.config import settings
from app.memory.quality import (
    compute_content_hash,
    contains_sensitive_secret,
    scrub_sensitive_text,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HindsightHealthStatus:
    """Structured health summary for Hindsight connectivity."""

    configured: bool
    reachable: bool
    status: str
    base_url: str
    api_version: str | None = None
    error: str | None = None


def _to_dict(value: Any) -> dict[str, Any]:
    """Convert SDK response objects into dictionaries safely."""
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    if hasattr(value, "__dict__"):
        return vars(value)
    return {"value": str(value)}


class HindsightMemoryService:
    """Company-scoped wrapper around the official Hindsight async client."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.base_url = (
            base_url if base_url is not None else settings.HINDSIGHT_API_URL
        ).strip()

        self.api_key = (
            api_key if api_key is not None else settings.HINDSIGHT_API_KEY
        ).strip() or None

        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.HINDSIGHT_TIMEOUT_SECONDS
        )

        self._client_factory = client_factory

    @staticmethod
    def company_bank_id(company_id: str) -> str:
        """Create an isolated memory bank identifier for each company."""
        cleaned = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "-"
            for ch in company_id.strip().lower()
        )

        if not cleaned:
            raise ValueError("company_id must not be empty")

        return f"company-{cleaned}"

    def _create_client(self) -> Any:
        """Create the Hindsight client."""
        if self._client_factory is not None:
            return self._client_factory()

        return Hindsight(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout_seconds,
            user_agent="nidhi-ai/0.2.0",
            max_attempts=1,
        )

    async def _close_client(self, client: Any) -> None:
        """Close the asynchronous client."""
        aclose = getattr(client, "aclose", None)

        if callable(aclose):
            await aclose()

    async def _ensure_company_bank(
        self,
        client: Any,
        bank_id: str,
        company_name: str | None = None,
    ) -> None:
        """Ensure the company's isolated memory bank exists."""
        acreate_bank = getattr(client, "acreate_bank", None)

        if not callable(acreate_bank):
            return

        try:
            await acreate_bank(
                bank_id=bank_id,
                name=company_name or bank_id,
                mission=(
                    "Retain business incidents, root causes, decisions, "
                    "approved actions, and operational outcomes strictly "
                    "for this company."
                ),
            )
        except Exception as exc:
            # The bank may already exist. The actual operation will report
            # any subsequent access or connectivity failure.
            logger.debug(
                "Hindsight bank check failed for %s: %s",
                bank_id,
                type(exc).__name__,
            )

    async def check_health(self) -> HindsightHealthStatus:
        """Check whether the Hindsight server is reachable."""
        if not self.base_url and self._client_factory is None:
            return HindsightHealthStatus(
                configured=False,
                reachable=False,
                status="unconfigured",
                base_url="",
                error="HINDSIGHT_API_URL is not configured.",
            )

        client = self._create_client()

        try:
            version_info = await client.aget_version()
            api_version = getattr(version_info, "api_version", None)

            return HindsightHealthStatus(
                configured=True,
                reachable=True,
                status="available",
                base_url=self.base_url,
                api_version=(
                    str(api_version) if api_version is not None else None
                ),
            )

        except Exception as exc:
            logger.debug(
                "Hindsight server unavailable at %s: %s",
                self.base_url,
                type(exc).__name__,
            )

            return HindsightHealthStatus(
                configured=True,
                reachable=False,
                status="unavailable",
                base_url=self.base_url,
                error=f"Hindsight server unreachable ({type(exc).__name__}).",
            )

        finally:
            await self._close_client(client)

    async def retain_company_memory(
        self,
        company_id: str,
        content: str,
        *,
        context: str | None = None,
        metadata: dict[str, str] | None = None,
        document_id: str | None = None,
        tags: list[str] | None = None,
        timestamp: datetime | str | None = None,
        company_name: str | None = None,
        source_type: str = "manual",
        source_id: str | None = None,
        fact_status: str = "remembered_experience",
    ) -> dict[str, Any]:
        """Store a business experience in the company's isolated bank."""
        bank_id = self.company_bank_id(company_id)

        if not self.base_url and self._client_factory is None:
            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "reason": "HINDSIGHT_API_URL not set",
            }

        if contains_sensitive_secret(content):
            return {
                "status": "rejected",
                "bank_id": bank_id,
                "reason": (
                    "Memory rejected because content appears to contain "
                    "passwords, tokens, or API keys."
                ),
            }

        clean_content = scrub_sensitive_text(content)

        if len(clean_content) < 10:
            return {
                "status": "rejected",
                "bank_id": bank_id,
                "reason": "Memory content is too short or empty.",
            }

        digest = compute_content_hash(clean_content)

        resolved_doc_id = (
            document_id or f"nidhi-{company_id[:8]}-{digest[:16]}"
        )

        resolved_timestamp = timestamp or datetime.now(timezone.utc)

        # Sanitize caller metadata first.
        merged_metadata: dict[str, str] = {}

        if metadata:
            for key, value in metadata.items():
                merged_metadata[str(key)] = scrub_sensitive_text(str(value))

        # Trusted server values always override caller-supplied metadata.
        merged_metadata.update({
            "company_id": company_id,
            "source_type": source_type,
            "fact_status": fact_status,
            "content_hash": digest,
        })

        if source_id:
            merged_metadata["source_id"] = source_id

        resolved_tags = list(
            dict.fromkeys([
                *(tags or []),
                f"company:{company_id}",
                source_type,
            ])
        )

        client = self._create_client()

        try:
            await self._ensure_company_bank(
                client,
                bank_id,
                company_name=company_name,
            )

            response = await client.aretain(
                bank_id=bank_id,
                content=clean_content,
                timestamp=resolved_timestamp,
                context=context or source_type,
                document_id=resolved_doc_id,
                metadata=merged_metadata,
                tags=resolved_tags,
                update_mode="replace",
            )

            return {
                "status": "retained",
                "bank_id": bank_id,
                "document_id": resolved_doc_id,
                "content_hash": digest,
                "result": _to_dict(response),
            }

        except Exception as exc:
            logger.warning(
                "Hindsight retain failed: %s",
                type(exc).__name__,
            )

            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "reason": f"Hindsight retain failed ({type(exc).__name__})",
            }

        finally:
            await self._close_client(client)

    async def recall_company_memory(
        self,
        company_id: str,
        query: str,
        *,
        budget: str = "mid",
        max_tokens: int = 2048,
    ) -> dict[str, Any]:
        """Recall relevant experiences from the company's memory bank."""
        bank_id = self.company_bank_id(company_id)

        if not self.base_url and self._client_factory is None:
            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "results": [],
                "reason": "HINDSIGHT_API_URL not set",
            }

        client = self._create_client()

        try:
            response = await client.arecall(
                bank_id=bank_id,
                query=query,
                budget=budget,
                max_tokens=max_tokens,
                include_entities=True,
            )

            formatted_results = []

            for item in getattr(response, "results", None) or []:
                item_dict = _to_dict(item)
                item_dict["source_label"] = (
                    "hindsight_remembered_experience"
                )
                formatted_results.append(item_dict)

            return {
                "status": "ok",
                "bank_id": bank_id,
                "results": formatted_results,
            }

        except Exception as exc:
            logger.warning(
                "Hindsight recall failed: %s",
                type(exc).__name__,
            )

            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "results": [],
                "reason": f"Hindsight recall failed ({type(exc).__name__})",
            }

        finally:
            await self._close_client(client)

    async def reflect_company_memory(
        self,
        company_id: str,
        query: str,
        *,
        context: str | None = None,
        budget: str = "low",
    ) -> dict[str, Any]:
        """Reflect over the company's remembered knowledge."""
        bank_id = self.company_bank_id(company_id)

        if not self.base_url and self._client_factory is None:
            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "text": None,
                "facts": [],
                "reason": "HINDSIGHT_API_URL not set",
            }

        client = self._create_client()

        try:
            response = await client.areflect(
                bank_id=bank_id,
                query=query,
                context=context,
                budget=budget,
                include_facts=True,
            )

            based_on_raw = getattr(response, "based_on", None) or []

            facts = [
                _to_dict(item)
                for item in based_on_raw
            ]

            return {
                "status": "ok",
                "bank_id": bank_id,
                "text": getattr(response, "text", None),
                "facts": facts,
                "source_label": "hindsight_reflection",
            }

        except Exception as exc:
            logger.warning(
                "Hindsight reflect failed: %s",
                type(exc).__name__,
            )

            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "text": None,
                "facts": [],
                "reason": f"Hindsight reflect failed ({type(exc).__name__})",
            }

        finally:
            await self._close_client(client)

    async def list_company_memories(
        self,
        company_id: str,
        *,
        query: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List stored memory documents for a company."""
        bank_id = self.company_bank_id(company_id)

        if not self.base_url and self._client_factory is None:
            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "items": [],
                "reason": "HINDSIGHT_API_URL not set",
            }

        client = self._create_client()

        try:
            docs_response = await client.documents.list_documents(
                bank_id=bank_id,
                q=query or None,
                limit=max(1, min(limit, 100)),
            )

            raw_items = getattr(docs_response, "items", None) or []

            items = [
                _to_dict(item)
                for item in raw_items
            ]

            return {
                "status": "ok",
                "bank_id": bank_id,
                "total": getattr(docs_response, "total", len(items)),
                "items": items,
            }

        except Exception as exc:
            logger.warning(
                "Hindsight list failed: %s",
                type(exc).__name__,
            )

            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "total": 0,
                "items": [],
                "reason": f"Hindsight list failed ({type(exc).__name__})",
            }

        finally:
            await self._close_client(client)

    async def delete_company_memory(
        self,
        company_id: str,
        document_id: str,
    ) -> dict[str, Any]:
        """Delete a memory document from the company's isolated bank."""
        bank_id = self.company_bank_id(company_id)

        if not self.base_url and self._client_factory is None:
            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "reason": "HINDSIGHT_API_URL not set",
            }

        client = self._create_client()

        try:
            result = await client.documents.delete_document(
                bank_id=bank_id,
                document_id=document_id,
            )

            return {
                "status": "deleted",
                "bank_id": bank_id,
                "document_id": document_id,
                "result": _to_dict(result),
            }

        except Exception as exc:
            logger.warning(
                "Hindsight delete failed: %s",
                type(exc).__name__,
            )

            return {
                "status": "unavailable",
                "bank_id": bank_id,
                "document_id": document_id,
                "reason": f"Hindsight delete failed ({type(exc).__name__})",
            }

        finally:
            await self._close_client(client)
