from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


JobState = Literal["queued", "running", "failed", "completed"]


class ModelOption(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    label: str
    description: str
    family: str
    sources: int
    size_mb: int = Field(alias="sizeMb")


class JobPhase(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    key: str
    label: str
    status: Literal["pending", "active", "done", "error"]


class JobSummary(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    job_id: str = Field(alias="jobId")
    file_name: str = Field(alias="fileName")
    model: str
    status: JobState
    progress: int
    phase: str
    error: str | None = None
    stems: list[str] = Field(default_factory=list)
    phases: list[JobPhase] = Field(default_factory=list)


class CreateJobResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    job_id: str = Field(alias="jobId")


class StemArtifact(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    preview_url: str = Field(alias="previewUrl")
    download_url: str = Field(alias="downloadUrl")


class JobArtifacts(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    job_id: str = Field(alias="jobId")
    master_preview_url: str = Field(alias="masterPreviewUrl")
    waveform_url: str = Field(alias="waveformUrl")
    download_all_url: str = Field(alias="downloadAllUrl")
    stems: list[StemArtifact]


class SystemStatus(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    gpu_mode: str = Field(alias="gpuMode")
    active_job: bool = Field(alias="activeJob")
    gpu_name: str | None = Field(default=None, alias="gpuName")
    vram_free_mb: int | None = Field(default=None, alias="vramFreeMb")
