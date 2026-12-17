"""Pydantic schemas for health, readiness, and Phase 2 platform status."""

from pydantic import BaseModel


class DatabaseStatus(BaseModel):
    connected: bool
    dialect: str
    detail: str


class LLMStatus(BaseModel):
    provider: str
    configured: bool
    default_model: str


class HindsightStatus(BaseModel):
    configured: bool
    reachable: bool
    status: str
    base_url: str
    api_version: str | None = None
    error: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    tagline: str
    version: str
    environment: str
    database: DatabaseStatus
    llm: LLMStatus
    hindsight: HindsightStatus


class PlannedModuleInfo(BaseModel):
    id: str
    name: str
    status: str
    phase: str


class PlatformOverviewResponse(BaseModel):
    app_name: str
    tagline: str
    current_phase: str
    database_backend: str
    planned_modules: list[PlannedModuleInfo]
