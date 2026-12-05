from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse

from app.schemas.responses import HealthResponse, ProjectMetadata, SourceRecord
from app.services import phase7_data as data
from app.services.phase7_data import DataProductIntegrityError

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="atmosiq-api", version="0.7.0")


@router.get("/meta", response_model=ProjectMetadata)
def metadata() -> ProjectMetadata:
    overview = data.get_overview()
    return ProjectMetadata(
        project_name="AtmosIQ",
        city="Hyderabad",
        state="Telangana",
        country="India",
        current_phase=overview["current_phase"],
        data_readiness=overview["data_readiness"],
        primary_forecast_target="PM2.5",
        station_count=overview.get("station_count"),
        latest_observation_at=overview.get("latest_observation_at"),
        message=overview["message"],
    )


@router.get("/sources", response_model=list[SourceRecord])
def sources() -> list[SourceRecord]:
    return [SourceRecord(**row) for row in data.get_sources()]


@router.get("/overview")
def overview() -> dict:
    return data.get_overview()


@router.get("/stations")
def stations() -> dict:
    try:
        return data.get_stations()
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/observations/trends")
def observation_trends(
    station: str | None = Query(default=None),
    pollutant: str = Query(default="pm25", pattern="^(pm25|pm10)$"),
    grain: str = Query(default="day", pattern="^(day|month)$"),
    limit: int = Query(default=180, ge=1, le=500),
) -> dict:
    try:
        return data.get_trends(station=station, pollutant=pollutant, grain=grain, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/analytics")
def analytics() -> dict:
    try:
        return data.get_analytics()
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/hyperlocal")
def hyperlocal() -> dict:
    try:
        return data.get_hyperlocal()
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/events")
def events(
    station: str | None = Query(default=None),
    pollutant: str | None = Query(default=None, pattern="^(PM2\\.5|PM10|pm2\\.5|pm10)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict:
    try:
        return data.get_events(station=station, pollutant=pollutant, limit=limit, offset=offset)
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/anomalies")
def anomalies(
    station: str | None = Query(default=None),
    pollutant: str | None = Query(default=None, pattern="^(PM2\\.5|PM10|pm2\\.5|pm10)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict:
    try:
        return data.get_anomalies(station=station, pollutant=pollutant, limit=limit, offset=offset)
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/forecasts")
def forecasts() -> dict:
    try:
        return data.get_forecasts()
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/models")
def models() -> dict:
    try:
        return data.get_models()
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/methodology")
def methodology() -> dict:
    return data.get_methodology()


@router.get("/reports/{phase}", response_class=PlainTextResponse)
def phase_report(phase: int) -> str:
    try:
        return data.get_report_text(phase)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except data.DataProductUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataProductIntegrityError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
