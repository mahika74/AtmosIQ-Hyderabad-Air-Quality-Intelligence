from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ProjectMetadata(BaseModel):
    project_name: str
    city: str
    state: str
    country: str
    current_phase: str
    data_readiness: Literal["awaiting_audit", "audited", "ingested"]
    primary_forecast_target: str
    station_count: int | None
    latest_observation_at: str | None
    message: str


class SourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    category: Literal["air_quality", "meteorology"]
    url: str
    status: Literal["pending_audit", "candidate", "verified"]
    note: str


class StationCollection(BaseModel):
    status: Literal["awaiting_audit", "available", "unavailable"]
    stations: list[dict[str, str | float | None]]
    message: str
