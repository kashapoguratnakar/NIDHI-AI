"""Safe, tenant-isolated tool registry for the central NIDHI AI agent."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Awaitable, Callable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.memory.hindsight_service import HindsightMemoryService
from app.models.rbac import Membership, Role
from app.security.dependencies import TenantContext

ToolHandler = Callable[[dict[str, Any], TenantContext, AsyncSession], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    parameters_schema: dict[str, Any]
    allowed_roles: tuple[str, ...]
    handler: ToolHandler

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema,
            },
        }


async def _tool_get_workspace_context(
    _args: dict[str, Any],
    tenant: TenantContext,
    db: AsyncSession,
) -> dict[str, Any]:
    """Deterministic DB lookup of the caller's company workspace and role breakdown."""
    total_members = await db.scalar(
        select(func.count(Membership.id)).where(
            Membership.company_id == tenant.company.id,
            Membership.is_active.is_(True),
        )
    )
    role_rows = (
        await db.execute(
            select(Role.name, func.count(Membership.id))
            .join(Membership, Membership.role_id == Role.id)
            .where(
                Membership.company_id == tenant.company.id,
                Membership.is_active.is_(True),
            )
            .group_by(Role.name)
        )
    ).all()
    return {
        "company_id": tenant.company.id,
        "company_name": tenant.company.name,
        "slug": tenant.company.slug,
        "industry": tenant.company.industry,
        "caller_email": tenant.user.email,
        "caller_role": tenant.role_name,
        "active_member_count": int(total_members or 0),
        "role_breakdown": {name: int(count) for name, count in role_rows},
        "source": "authoritative_database",
    }


async def _tool_get_platform_capability_status(
    _args: dict[str, Any],
    tenant: TenantContext,
    _db: AsyncSession,
) -> dict[str, Any]:
    """Report real status of NIDHI AI subsystems without fabricating unavailable modules."""
    hindsight = HindsightMemoryService()
    hs_status = await hindsight.check_health()
    return {
        "company_id": tenant.company.id,
        "active_capabilities": [
            "Authentication & RBAC (Admin, Manager, Analyst, Viewer)",
            "Company Workspace Isolation",
            "Central Conversational AI Agent (Phase 4)",
            "Deterministic Financial Calculator Helper",
        ],
        "planned_modules": [
            {"name": "Revenue Leak Hunter", "phase": "Phase 6", "status": "not_yet_implemented"},
            {"name": "CloudSpend AI", "phase": "Phase 7", "status": "not_yet_implemented"},
            {"name": "Customer Rescue AI", "phase": "Phase 7", "status": "not_yet_implemented"},
            {"name": "BugPredict AI / CompliancePilot / API Guardian / SupportMemory / PriceMind / WorkflowX / LicenseRecover", "phase": "Phase 11", "status": "not_yet_implemented"},
        ],
        "hindsight_memory": {
            "status": hs_status.status,
            "reachable": hs_status.reachable,
            "note": hs_status.error or "online",
        },
        "source": "system_runtime_check",
    }


async def _tool_calculate_financial_metrics(
    args: dict[str, Any],
    tenant: TenantContext,
    _db: AsyncSession,
) -> dict[str, Any]:
    """Deterministic Python Decimal calculation engine for financial queries."""
    operation = str(args.get("operation", "")).strip().lower()
    currency = str(args.get("currency", "USD")).upper()[:8]
    raw_values = args.get("values", [])
    if not isinstance(raw_values, list) or not raw_values:
        return {"error": "Provide a non-empty list of numeric 'values'.", "company_id": tenant.company.id}

    try:
        nums = [Decimal(str(v)) for v in raw_values]
    except (InvalidOperation, ValueError):
        return {"error": "All values must be valid numbers.", "company_id": tenant.company.id}

    q = Decimal("0.01")
    if operation == "sum":
        result = sum(nums, Decimal("0")).quantize(q, rounding=ROUND_HALF_UP)
        method = "exact Decimal sum"
    elif operation == "annualize_monthly":
        result = (nums[0] * Decimal("12")).quantize(q, rounding=ROUND_HALF_UP)
        method = "monthly_amount * 12"
    elif operation == "difference" and len(nums) >= 2:
        result = (nums[0] - nums[1]).quantize(q, rounding=ROUND_HALF_UP)
        method = "values[0] - values[1]"
    elif operation == "percentage_change" and len(nums) >= 2:
        if nums[0] == 0:
            return {"error": "Baseline values[0] cannot be zero for percentage_change.", "company_id": tenant.company.id}
        result = (((nums[1] - nums[0]) / nums[0]) * Decimal("100")).quantize(q, rounding=ROUND_HALF_UP)
        method = "((values[1] - values[0]) / values[0]) * 100"
        return {
            "company_id": tenant.company.id,
            "operation": operation,
            "result_percent": str(result),
            "calculation_method": method,
            "source": "deterministic_python_decimal",
        }
    elif operation == "margin_pct" and len(nums) >= 2:
        revenue, cost = nums[0], nums[1]
        if revenue == 0:
            return {"error": "Revenue (values[0]) cannot be zero for margin_pct.", "company_id": tenant.company.id}
        result = (((revenue - cost) / revenue) * Decimal("100")).quantize(q, rounding=ROUND_HALF_UP)
        method = "((revenue - cost) / revenue) * 100"
        return {
            "company_id": tenant.company.id,
            "operation": operation,
            "margin_percent": str(result),
            "calculation_method": method,
            "source": "deterministic_python_decimal",
        }
    else:
        return {
            "error": "Unsupported operation or insufficient values. Use sum, difference, annualize_monthly, percentage_change, or margin_pct.",
            "company_id": tenant.company.id,
        }

    return {
        "company_id": tenant.company.id,
        "operation": operation,
        "amount": str(result),
        "currency": currency,
        "calculation_method": method,
        "source": "deterministic_python_decimal",
    }


class AgentToolRegistry:
    """Allow-listed, role-checked tool registry preventing unauthorized tool calls."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self.register(
            RegisteredTool(
                name="get_workspace_context",
                description="Fetch verified company workspace details, active member count, role breakdown, and caller role from the database.",
                parameters_schema={"type": "object", "properties": {}, "required": []},
                allowed_roles=("Admin", "Manager", "Analyst", "Viewer"),
                handler=_tool_get_workspace_context,
            )
        )
        self.register(
            RegisteredTool(
                name="get_platform_capability_status",
                description="Check which NIDHI AI intelligence modules and memory services are currently active vs planned.",
                parameters_schema={"type": "object", "properties": {}, "required": []},
                allowed_roles=("Admin", "Manager", "Analyst", "Viewer"),
                handler=_tool_get_platform_capability_status,
            )
        )
        self.register(
            RegisteredTool(
                name="calculate_financial_metrics",
                description="Perform exact deterministic financial calculations in Python (sum, difference, annualize_monthly, percentage_change, margin_pct).",
                parameters_schema={
                    "type": "object",
                    "properties": {
                        "operation": {
                            "type": "string",
                            "enum": ["sum", "difference", "annualize_monthly", "percentage_change", "margin_pct"],
                        },
                        "values": {
                            "type": "array",
                            "items": {"type": "number"},
                        },
                        "currency": {"type": "string"},
                    },
                    "required": ["operation", "values"],
                },
                allowed_roles=("Admin", "Manager", "Analyst", "Viewer"),
                handler=_tool_calculate_financial_metrics,
            )
        )

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def openai_schemas_for_role(self, role_name: str) -> list[dict[str, Any]]:
        return [
            tool.to_openai_tool()
            for tool in self._tools.values()
            if role_name in tool.allowed_roles
        ]

    async def execute(
        self,
        *,
        name: str,
        arguments_json: str,
        tenant: TenantContext,
        db: AsyncSession,
    ) -> dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            return {"error": f"Tool '{name}' is not registered."}
        if tenant.role_name not in tool.allowed_roles:
            return {"error": f"Role '{tenant.role_name}' is not authorized to run '{name}'."}
        try:
            parsed_args = json.loads(arguments_json) if arguments_json else {}
            if not isinstance(parsed_args, dict):
                parsed_args = {}
        except json.JSONDecodeError:
            return {"error": f"Invalid JSON arguments for tool '{name}'."}

        return await tool.handler(parsed_args, tenant, db)
