"""Health and Phase 2 platform status endpoints."""

from fastapi import APIRouter

from app.core.config import settings
from app.database.session import check_db_connection
from app.memory.hindsight_service import HindsightMemoryService
from app.schemas.health import (
    DatabaseStatus,
    HealthResponse,
    HindsightStatus,
    LLMStatus,
    PlannedModuleInfo,
    PlatformOverviewResponse,
)

router = APIRouter(tags=["health"])

_PLANNED_MODULES: list[PlannedModuleInfo] = [
    PlannedModuleInfo(id="revenue-leak-hunter", name="Revenue Leak Hunter", status="planned", phase="Phase 6"),
    PlannedModuleInfo(id="cloudspend-ai", name="CloudSpend AI", status="planned", phase="Phase 7"),
    PlannedModuleInfo(id="customer-rescue-ai", name="Customer Rescue AI", status="planned", phase="Phase 7"),
    PlannedModuleInfo(id="bugpredict-ai", name="BugPredict AI", status="planned", phase="Phase 11"),
    PlannedModuleInfo(id="compliancepilot", name="CompliancePilot", status="planned", phase="Phase 11"),
    PlannedModuleInfo(id="api-guardian", name="API Guardian", status="planned", phase="Phase 11"),
    PlannedModuleInfo(id="supportmemory-ai", name="SupportMemory AI", status="planned", phase="Phase 11"),
    PlannedModuleInfo(id="pricemind-ai", name="PriceMind AI", status="planned", phase="Phase 11"),
    PlannedModuleInfo(id="workflowx", name="WorkflowX", status="planned", phase="Phase 11"),
    PlannedModuleInfo(id="licenserecover-ai", name="LicenseRecover AI", status="planned", phase="Phase 11"),
]


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return real backend, database, Groq configuration, and Hindsight connectivity status."""
    db_ok, db_dialect, db_detail = await check_db_connection()
    hindsight_service = HindsightMemoryService()
    hindsight_status = await hindsight_service.check_health()

    overall_status = "ok" if db_ok else "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.APP_NAME,
        tagline=settings.APP_TAGLINE,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        database=DatabaseStatus(
            connected=db_ok,
            dialect=db_dialect,
            detail=db_detail,
        ),
        llm=LLMStatus(
            provider="groq",
            configured=settings.groq_configured,
            default_model=settings.GROQ_DEFAULT_MODEL,
        ),
        hindsight=HindsightStatus(
            configured=hindsight_status.configured,
            reachable=hindsight_status.reachable,
            status=hindsight_status.status,
            base_url=hindsight_status.base_url,
            api_version=hindsight_status.api_version,
            error=hindsight_status.error,
        ),
    )


@router.get("/platform/overview", response_model=PlatformOverviewResponse)
async def get_platform_overview() -> PlatformOverviewResponse:
    """Return honest Phase 2 platform architecture and planned module roadmap."""
    return PlatformOverviewResponse(
        app_name=settings.APP_NAME,
        tagline=settings.APP_TAGLINE,
        current_phase="Phase 2: Core Architecture & Database Foundation",
        database_backend=settings.database_backend,
        planned_modules=_PLANNED_MODULES,
    )
