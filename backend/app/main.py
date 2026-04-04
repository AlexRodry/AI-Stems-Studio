from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.routes.api import router as api_router
from app.services.jobs import JobManager
from app.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    current_settings = settings or get_settings()
    current_settings.jobs_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="AI Stems Studio")
    app.state.settings = current_settings
    app.state.job_manager = JobManager(current_settings)
    app.include_router(api_router)

    dist_dir = current_settings.frontend_dist_dir
    if dist_dir.exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/", response_class=HTMLResponse)
        async def frontend_index() -> str:
            return (dist_dir / "index.html").read_text(encoding="utf-8")

        @app.get("/{full_path:path}")
        async def frontend_fallback(full_path: str):
            target = dist_dir / full_path
            if full_path and target.exists() and target.is_file():
                return FileResponse(target)
            return (dist_dir / "index.html").read_text(encoding="utf-8")

    return app


app = create_app()
