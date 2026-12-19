from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from app.services.jobs import JobManager


router = APIRouter(prefix="/api")


def get_manager(request: Request) -> JobManager:
    return request.app.state.job_manager


@router.get("/models")
def list_models(manager: JobManager = Depends(get_manager)):
    return JSONResponse([model.model_dump(by_alias=True) for model in manager.model_catalog])


@router.get("/system")
def get_system(manager: JobManager = Depends(get_manager)):
    return manager.system_status().model_dump(by_alias=True)


@router.post("/jobs")
async def create_job(
    model: str = Form(...),
    file: UploadFile = File(...),
    manager: JobManager = Depends(get_manager),
):
    job_id = await manager.create_job(file, model)
    return {"jobId": job_id}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, manager: JobManager = Depends(get_manager)):
    return manager.get_job_summary(job_id).model_dump(by_alias=True)


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, manager: JobManager = Depends(get_manager)):
    manager.delete_job(job_id)
    return {"ok": True}


@router.get("/jobs/{job_id}/artifacts")
def get_artifacts(job_id: str, manager: JobManager = Depends(get_manager)):
    return manager.get_artifacts(job_id).model_dump(by_alias=True)


@router.get("/jobs/{job_id}/preview/{stem}")
def get_preview(job_id: str, stem: str, manager: JobManager = Depends(get_manager)):
    return FileResponse(manager.resolve_preview(job_id, stem), media_type="audio/mpeg")


@router.get("/jobs/{job_id}/waveform")
def get_waveform(job_id: str, manager: JobManager = Depends(get_manager)):
    return FileResponse(manager.resolve_waveform(job_id), media_type="application/json")


@router.get("/jobs/{job_id}/download/{stem}")
def get_download(job_id: str, stem: str, manager: JobManager = Depends(get_manager)):
    path = manager.resolve_download(job_id, stem)
    media_type = "application/zip" if stem == "all" else "audio/wav"
    return FileResponse(path, media_type=media_type, filename=path.name)
