from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api.routes import router
from app.data_pipeline.config import PROJECT_ROOT

APP_ENV = os.getenv("ATMOSIQ_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

app = FastAPI(
    title="AtmosIQ API",
    description="Read-only environmental intelligence API for verified Hyderabad air-quality data products.",
    version="0.7.0",
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)

# Development uses Vite on a separate local port. Production serves the built
# frontend from this same FastAPI origin and therefore needs no cross-origin access.
if not IS_PRODUCTION:
    configured_origins = os.getenv("ATMOSIQ_CORS_ORIGINS", "").strip()
    allowed_origins = (
        [origin.strip() for origin in configured_origins.split(",") if origin.strip()]
        if configured_origins
        else ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Accept", "Content-Type"],
    )


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    return response


app.include_router(router, prefix="/api/v1")


def _safe_frontend_file(requested_path: str) -> Path | None:
    """Return a built frontend file only when it stays inside frontend/dist."""
    root = FRONTEND_DIST.resolve()
    candidate = (root / requested_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


@app.get("/", include_in_schema=False)
def root():
    index = FRONTEND_DIST / "index.html"
    if IS_PRODUCTION and index.is_file():
        return FileResponse(index)
    return {
        "name": "AtmosIQ API",
        "docs": None if IS_PRODUCTION else "/docs",
        "health": "/api/v1/health",
        "phase": "7",
        "frontend": "built" if index.is_file() else "not_built",
    }


@app.get("/{requested_path:path}", include_in_schema=False)
def serve_frontend(requested_path: str):
    if not IS_PRODUCTION:
        raise HTTPException(status_code=404, detail="Frontend static serving is enabled only in production mode.")

    # Never let an unknown API or hidden documentation route fall through to the React SPA.
    if requested_path == "api" or requested_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found.")
    if requested_path in {"docs", "redoc", "openapi.json"}:
        raise HTTPException(status_code=404, detail="API documentation is disabled in production mode.")

    frontend_file = _safe_frontend_file(requested_path)
    if frontend_file is not None:
        return FileResponse(frontend_file)

    # Client-side routes such as /stations are served by React Router/state.
    # Missing asset-like paths should remain 404 instead of returning index.html.
    if Path(requested_path).suffix:
        raise HTTPException(status_code=404, detail="Frontend asset not found.")

    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="Frontend build is not available. Run npm run build.")
    return FileResponse(index)
