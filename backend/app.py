from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.perspectives import default_perspective_configs
from backend.schemas import AppSettingsResponse, RunCreateRequest, RunResponse
from backend.settings import load_settings
from backend.task_manager import TaskManager


settings = load_settings()
manager = TaskManager(settings)

app = FastAPI(title="CrowdWisdom", version="0.1.8")


def _format_validation_error(exc: RequestValidationError) -> str:
    parts: list[str] = []
    for error in exc.errors():
        loc = ".".join(str(item) for item in error.get("loc", []) if item != "body")
        msg = str(error.get("msg", "Invalid value"))
        if loc:
            parts.append(f"{loc}: {msg}")
        else:
            parts.append(msg)
    return "; ".join(parts) or "Invalid request payload"


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": _format_validation_error(exc),
            "errors": exc.errors(),
        },
    )

static_dir = settings.project_root / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/settings", response_model=AppSettingsResponse)
def get_settings() -> dict:
    return {
        "default_model": settings.default_model,
        "default_agents_count": settings.default_agents_count,
        "max_agents_count": settings.max_agents_count,
        "available_models": settings.available_models,
        "model_labels": settings.model_labels,
        "agent_parallel_limit": settings.agent_parallel_limit,
        "agent_timeout_seconds": settings.agent_timeout_seconds,
        "use_mock_default": settings.use_mock,
        "perspectives": default_perspective_configs(settings.default_agents_count),
    }


@app.post("/api/runs", response_model=RunResponse)
async def create_run(request: RunCreateRequest) -> dict:
    try:
        run = await manager.create_run(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return run.response_dict()


@app.get("/api/runs/{run_id}", response_model=RunResponse)
def get_run(run_id: str) -> dict:
    run = manager.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run.response_dict()


@app.get("/api/runs/{run_id}/export")
def export_run(run_id: str) -> FileResponse:
    path = manager.export_path(run_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Export file not found")
    return FileResponse(path, media_type="application/json", filename=Path(path).name)
