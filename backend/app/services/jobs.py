from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

from app.data.models import MODEL_CATALOG, MODEL_LOOKUP
from app.services.audio import create_preview, create_waveform, load_wav_tensor, normalize_input, write_wav_tensor
from app.settings import Settings
from app.types import JobArtifacts, JobSummary, StemArtifact, SystemStatus

PHASE_DEFINITION = [
    ("upload", "Archivo recibido"),
    ("prepare", "Preparando audio"),
    ("separate", "Separando stems"),
    ("package", "Empaquetando resultados"),
    ("complete", "Listo para escuchar"),
]

PREFERRED_STEM_ORDER = {
    "drums": 0,
    "bass": 1,
    "other": 2,
    "vocals": 3,
    "guitar": 4,
    "piano": 5,
}


def gpu_info() -> tuple[str | None, int | None]:
    """Nombre y VRAM libre en MB, o nada si no hay GPU NVIDIA a la vista."""
    command = ["nvidia-smi", "--query-gpu=name,memory.free", "--format=csv,noheader,nounits"]
    try:
        line = subprocess.run(command, capture_output=True, text=True, timeout=5, check=True).stdout.splitlines()[0]
        name, free = line.rsplit(",", 1)
        return name.strip(), int(free)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None, None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="demucs-job")
        self.settings.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._recover_manifests()

    def _recover_manifests(self) -> None:
        for manifest_path in self.settings.jobs_dir.glob("*/manifest.json"):
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest["status"] in {"queued", "running"}:
                manifest["status"] = "failed"
                manifest["error"] = "El proceso se interrumpio por un reinicio del servicio."
                manifest["updatedAt"] = utc_now()
                manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    @property
    def model_catalog(self):
        return MODEL_CATALOG

    def system_status(self) -> SystemStatus:
        gpu_name, vram_free_mb = gpu_info()
        return SystemStatus(
            gpuMode="NVIDIA CUDA", activeJob=self.has_active_job(), gpuName=gpu_name, vramFreeMb=vram_free_mb
        )

    def has_active_job(self) -> bool:
        for manifest_path in self.settings.jobs_dir.glob("*/manifest.json"):
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest["status"] in {"queued", "running"}:
                return True
        return False

    def _job_dir(self, job_id: str) -> Path:
        return self.settings.jobs_dir / job_id

    def _manifest_path(self, job_id: str) -> Path:
        return self._job_dir(job_id) / "manifest.json"

    def _read_manifest(self, job_id: str) -> dict[str, Any]:
        manifest_path = self._manifest_path(job_id)
        if not manifest_path.exists():
            raise HTTPException(status_code=404, detail="No existe ese trabajo.")
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    def _write_manifest(self, job_id: str, manifest: dict[str, Any]) -> None:
        manifest["updatedAt"] = utc_now()
        self._manifest_path(job_id).write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def _phase_payload(self, active_key: str, status: str) -> list[dict[str, str]]:
        phases: list[dict[str, str]] = []
        active_index = next(index for index, (key, _) in enumerate(PHASE_DEFINITION) if key == active_key)
        for index, (key, label) in enumerate(PHASE_DEFINITION):
            phase_status = "pending"
            if status == "failed" and index == active_index:
                phase_status = "error"
            elif index < active_index:
                phase_status = "done"
            elif index == active_index:
                phase_status = "active"
            phases.append({"key": key, "label": label, "status": phase_status})
        return phases

    def _sanitize_filename(self, file_name: str) -> str:
        stem = Path(file_name).stem.lower()
        return re.sub(r"[^a-z0-9_-]+", "-", stem).strip("-") or "track"

    async def create_job(self, upload_file: UploadFile, model: str) -> str:
        if model not in MODEL_LOOKUP:
            raise HTTPException(status_code=400, detail="El modelo seleccionado no existe.")
        extension = Path(upload_file.filename or "").suffix.lower()
        if extension not in self.settings.allowed_extensions:
            raise HTTPException(status_code=400, detail="Formato de archivo no soportado.")
        if self.has_active_job():
            raise HTTPException(status_code=409, detail="Ya hay un trabajo activo. Espera a que termine.")

        job_id = uuid.uuid4().hex[:12]
        job_dir = self._job_dir(job_id)
        source_dir = job_dir / "source"
        source_dir.mkdir(parents=True, exist_ok=True)
        original_path = source_dir / f"original{extension}"

        written = 0
        with original_path.open("wb") as handle:
            while chunk := await upload_file.read(1024 * 1024):
                written += len(chunk)
                if written > self.settings.max_upload_bytes:
                    shutil.rmtree(job_dir, ignore_errors=True)
                    raise HTTPException(status_code=413, detail="El archivo supera el limite permitido.")
                handle.write(chunk)

        manifest: dict[str, Any] = {
            "jobId": job_id,
            "fileName": upload_file.filename or original_path.name,
            "safeName": self._sanitize_filename(upload_file.filename or original_path.name),
            "model": model,
            "status": "queued",
            "progress": 5,
            "phase": "Archivo recibido",
            "phases": self._phase_payload("upload", "queued"),
            "stems": [],
            "error": None,
            "artifacts": {},
            "createdAt": utc_now(),
            "updatedAt": utc_now(),
        }
        self._write_manifest(job_id, manifest)
        self.executor.submit(self._process_job, job_id)
        return job_id

    def _update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress: int | None = None,
        phase_key: str | None = None,
        phase_label: str | None = None,
        stems: list[str] | None = None,
        error: str | None = None,
        artifacts: dict[str, Any] | None = None,
    ) -> None:
        with self.lock:
            manifest = self._read_manifest(job_id)
            if status is not None:
                manifest["status"] = status
            if progress is not None:
                manifest["progress"] = progress
            if phase_label is not None:
                manifest["phase"] = phase_label
            if phase_key is not None:
                manifest["phases"] = self._phase_payload(phase_key, manifest["status"])
            if stems is not None:
                manifest["stems"] = stems
            if error is not None:
                manifest["error"] = error
            if artifacts is not None:
                manifest["artifacts"] = artifacts
            self._write_manifest(job_id, manifest)

    def _run_demucs(self, model_name: str, source_path: Path, destination: Path) -> Path:
        import torch
        from demucs.apply import apply_model
        from demucs.pretrained import get_model

        destination.mkdir(parents=True, exist_ok=True)
        logs_dir = destination.parent / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        output_dir = destination / model_name / source_path.stem
        output_dir.mkdir(parents=True, exist_ok=True)

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = get_model(model_name)
        model.eval()
        mix, sample_rate = load_wav_tensor(source_path)
        if sample_rate != model.samplerate:
            raise RuntimeError(
                f"El audio interno tiene {sample_rate} Hz y el modelo espera {model.samplerate} Hz."
            )

        # Demucs normaliza la mezcla antes de inferencia y reescala la salida
        # al final. Sin este paso, algunos stems pueden degradarse mucho o
        # quedar casi mudos, especialmente en modelos como htdemucs_6s.
        reference = mix.mean(0)
        reference_mean = reference.mean()
        reference_std = reference.std() + 1e-8
        normalized_mix = (mix - reference_mean) / reference_std
        batch = normalized_mix.unsqueeze(0)
        log_lines = [
            f"device={device.type}",
            f"samplerate={sample_rate}",
            f"channels={mix.shape[0]}",
            f"frames={mix.shape[1]}",
            f"model={model_name}",
            f"normalized_mean={float(reference_mean):.8f}",
            f"normalized_std={float(reference_std):.8f}",
        ]

        with torch.inference_mode():
            estimates = apply_model(model, batch, shifts=1, split=True, overlap=0.25, progress=False, device=device)

        stems = estimates[0].detach().cpu()
        stems = stems * reference_std + reference_mean
        source_names = list(model.sources)
        for index, stem_name in enumerate(source_names):
            stem_path = output_dir / f"{stem_name}.wav"
            write_wav_tensor(stem_path, stems[index], sample_rate)
            log_lines.append(f"saved={stem_path.name}")

        (logs_dir / "demucs.stdout.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        (logs_dir / "demucs.stderr.log").write_text("", encoding="utf-8")
        return output_dir

    def _build_zip(self, job_id: str, stem_files: list[Path]) -> Path:
        download_dir = self._job_dir(job_id) / "artifacts"
        download_dir.mkdir(parents=True, exist_ok=True)
        zip_path = download_dir / "stems.zip"
        with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            for stem_file in stem_files:
                archive.write(stem_file, arcname=stem_file.name)
        return zip_path

    def _process_job(self, job_id: str) -> None:
        job_dir = self._job_dir(job_id)
        manifest = self._read_manifest(job_id)
        source_candidates = list((job_dir / "source").glob("original.*"))
        if not source_candidates:
            self._update_job(job_id, status="failed", progress=100, phase_key="upload", error="No se encontro el archivo original.")
            return

        original_path = source_candidates[0]
        work_path = job_dir / "work" / "source.wav"
        artifacts_dir = job_dir / "artifacts"

        try:
            current_phase_key = "prepare"
            current_phase_label = "Preparando audio"
            self._update_job(job_id, status="running", progress=15, phase_key="prepare", phase_label="Preparando audio")
            normalize_input(original_path, work_path)

            current_phase_key = "separate"
            current_phase_label = "Separando stems con Demucs"
            self._update_job(job_id, progress=45, phase_key="separate", phase_label="Separando stems con Demucs")
            stem_root = self._run_demucs(manifest["model"], work_path, job_dir / "separated")

            current_phase_key = "package"
            current_phase_label = "Generando previews y descargas"
            self._update_job(job_id, progress=82, phase_key="package", phase_label="Generando previews y descargas")
            stem_files = sorted(
                stem_root.glob("*.wav"),
                key=lambda item: (PREFERRED_STEM_ORDER.get(item.stem.lower(), 99), item.stem.lower()),
            )
            if not stem_files:
                raise RuntimeError("No se encontraron stems WAV en el resultado del modelo.")

            previews_dir = artifacts_dir / "previews"
            previews_dir.mkdir(parents=True, exist_ok=True)
            stem_artifacts: list[dict[str, str]] = []
            stem_names: list[str] = []
            for stem_file in stem_files:
                stem_name = stem_file.stem.lower()
                stem_names.append(stem_name)
                preview_path = previews_dir / f"{stem_name}.mp3"
                create_preview(stem_file, preview_path)
                stem_artifacts.append(
                    {
                        "name": stem_name,
                        "previewPath": str(preview_path),
                        "downloadPath": str(stem_file),
                    }
                )

            master_preview_path = artifacts_dir / "master.mp3"
            waveform_path = artifacts_dir / "waveform.json"
            create_preview(work_path, master_preview_path)
            create_waveform(work_path, waveform_path)
            zip_path = self._build_zip(job_id, stem_files)

            self._update_job(
                job_id,
                status="completed",
                progress=100,
                phase_key="complete",
                phase_label="Listo para escuchar",
                stems=stem_names,
                artifacts={
                    "masterPreviewPath": str(master_preview_path),
                    "waveformPath": str(waveform_path),
                    "downloadAllPath": str(zip_path),
                    "stems": stem_artifacts,
                },
            )
        except Exception as exc:  # noqa: BLE001
            self._update_job(
                job_id,
                status="failed",
                progress=100,
                phase_key=current_phase_key,
                phase_label=current_phase_label,
                error=str(exc),
            )

    def delete_job(self, job_id: str) -> None:
        if self._read_manifest(job_id)["status"] in {"queued", "running"}:
            raise HTTPException(status_code=409, detail="El trabajo sigue en marcha.")
        shutil.rmtree(self._job_dir(job_id))

    def get_job_summary(self, job_id: str) -> JobSummary:
        manifest = self._read_manifest(job_id)
        return JobSummary.model_validate(manifest)

    def get_artifacts(self, job_id: str) -> JobArtifacts:
        manifest = self._read_manifest(job_id)
        if manifest["status"] != "completed":
            raise HTTPException(status_code=409, detail="Los resultados todavia no estan listos.")
        artifacts = deepcopy(manifest["artifacts"])
        stem_items = [
            StemArtifact(
                name=item["name"],
                previewUrl=f"/api/jobs/{job_id}/preview/{item['name']}",
                downloadUrl=f"/api/jobs/{job_id}/download/{item['name']}",
            )
            for item in artifacts["stems"]
        ]
        return JobArtifacts(
            jobId=job_id,
            masterPreviewUrl=f"/api/jobs/{job_id}/preview/master",
            waveformUrl=f"/api/jobs/{job_id}/waveform",
            downloadAllUrl=f"/api/jobs/{job_id}/download/all",
            stems=stem_items,
        )

    def resolve_preview(self, job_id: str, stem: str) -> Path:
        manifest = self._read_manifest(job_id)
        if stem == "master":
            raw_path = manifest["artifacts"].get("masterPreviewPath")
            path = Path(raw_path) if raw_path else None
            if path and path.exists():
                return path
        for item in manifest["artifacts"].get("stems", []):
            if item["name"] == stem:
                raw_path = item.get("previewPath")
                path = Path(raw_path) if raw_path else None
                if path and path.exists():
                    return path
        raise HTTPException(status_code=404, detail="No existe esa preescucha.")

    def resolve_waveform(self, job_id: str) -> Path:
        manifest = self._read_manifest(job_id)
        raw_path = manifest["artifacts"].get("waveformPath")
        path = Path(raw_path) if raw_path else None
        if path is None or not path.exists():
            raise HTTPException(status_code=404, detail="No existe la forma de onda.")
        return path

    def resolve_download(self, job_id: str, stem: str) -> Path:
        manifest = self._read_manifest(job_id)
        if stem == "all":
            raw_path = manifest["artifacts"].get("downloadAllPath")
            path = Path(raw_path) if raw_path else None
            if path and path.exists():
                return path
        for item in manifest["artifacts"].get("stems", []):
            if item["name"] == stem:
                raw_path = item.get("downloadPath")
                path = Path(raw_path) if raw_path else None
                if path and path.exists():
                    return path
        raise HTTPException(status_code=404, detail="No existe ese archivo descargable.")
