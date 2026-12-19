"""Agente de ARO Music: hace en este PC las separaciones que pide el servidor.

El agente abre siempre la conexion, asi que el PC no expone nada y los trabajos esperan en el
servidor mientras esta apagado. Usa la API local de AI Stems Studio, que sigue funcionando sola.
Se activa con `docker compose --profile aro up -d` y ARO_MUSIC_URL y ARO_MUSIC_AGENT_TOKEN en `.env`.
"""
from __future__ import annotations

import hashlib
import logging
import os
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import httpx

logger = logging.getLogger("agent")

HEARTBEAT_SECONDS = 10
IDLE_SECONDS = 5
POLL_SECONDS = 2
# Lo que se insiste ante un corte de red; si dura mas, el servidor devuelve el trabajo a la cola.
RETRY_SECONDS = (1, 2, 5, 10, 20, 30)
CHUNK = 1024 * 1024


class JobLost(Exception):
    """El servidor ha cancelado el trabajo o se lo ha dado a otro."""


class JobFailed(Exception):
    """La separacion ha fallado en este PC."""


def mix_instrumental(stems: list[Path], target: Path) -> None:
    """Todo menos la voz, sumado sin cambiar el volumen."""
    inputs = [argument for stem in stems for argument in ("-i", str(stem))]
    command = [
        "ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", f"amix=inputs={len(stems)}:normalize=0",
        "-c:a", "pcm_s16le", "-ar", "44100", "-bitexact", str(target),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise JobFailed(f"No se pudo crear el instrumental: {result.stderr.strip()[-200:]}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def read_chunks(path: Path):
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            yield chunk


class Agent:
    def __init__(self, server: httpx.Client, studio: httpx.Client, name: str, stop: threading.Event | None = None):
        self.server = server
        self.studio = studio
        self.name = name
        self.stop = stop or threading.Event()
        self.lost = threading.Event()
        self.lock = threading.Lock()
        self.job: dict[str, Any] | None = None
        self.paused = False

    # --- Servidor -------------------------------------------------------------------------

    def _server(self, method: str, path: str, *, make: Callable[[], dict[str, Any]] = dict, **kwargs) -> httpx.Response:
        """Peticion con reintentos. `make` crea en cada intento lo que no se puede reenviar (un archivo a medias)."""
        for delay in (*RETRY_SECONDS, None):
            if self.lost.is_set():
                raise JobLost
            try:
                response = self.server.request(method, f"/api/stems/agent{path}", **kwargs, **make())
                if response.status_code == 409:
                    raise JobLost
                if response.status_code < 500 and response.status_code != 422:
                    response.raise_for_status()
                    return response
                error = f"HTTP {response.status_code}: {response.text[:200]}"
            except httpx.TransportError as exc:
                error = str(exc) or type(exc).__name__
            if delay is None:
                raise JobFailed(f"El servidor no ha aceptado {path.rsplit('/', 1)[-1]}: {error}")
            logger.warning("%s %s: %s; se repite en %s s", method, path, error, delay)
            self.stop.wait(delay)
            if self.stop.is_set():
                raise JobLost
        raise AssertionError("inalcanzable")

    def beat(self) -> None:
        with self.lock:
            job = dict(self.job) if self.job else None
        try:
            system = self.studio.get("/api/system").raise_for_status().json()
            models = [{"id": m["id"], "label": m["label"]} for m in self.studio.get("/api/models").raise_for_status().json()]
        except httpx.HTTPError:
            # Sin el estudio no se puede separar, pero el trabajo en curso decide el solo si ha fallado.
            if job is None:
                return
            system, models = {}, []
        payload = {
            "name": self.name, "gpu": system.get("gpuName"), "vram_free_mb": system.get("vramFreeMb"),
            "busy": bool(job or system.get("activeJob")), "models": models, "job": job,
        }
        answer = self.server.post("/api/stems/agent/heartbeat", json=payload).raise_for_status().json()
        self.paused = answer["paused"]
        if answer["job_valid"] is False:
            with self.lock:
                if self.job and job and (self.job["set_id"], self.job["attempt"]) == (job["set_id"], job["attempt"]):
                    self.lost.set()

    def beat_forever(self) -> None:
        while not self.stop.is_set():
            try:
                self.beat()
            except Exception as exc:  # noqa: BLE001 - un fallo suelto no puede dejar al agente sin senales
                logger.warning("Sin contacto con ARO Music: %s", exc)
            self.stop.wait(HEARTBEAT_SECONDS)

    def _progress(self, status: str, progress: int) -> None:
        with self.lock:
            if self.job:
                self.job |= {"status": status, "progress": min(99, progress)}

    # --- Trabajo --------------------------------------------------------------------------

    def run_once(self) -> bool:
        """Atiende un trabajo si lo hay. Falso si no habia nada que hacer."""
        if self.paused or self.studio.get("/api/system").raise_for_status().json()["activeJob"]:
            return False
        job = self.server.post("/api/stems/agent/claim", json={"name": self.name}).raise_for_status().json()["job"]
        if not job:
            return False
        logger.info("Trabajo %s (%s), intento %s", job["set_id"], job["model"], job["attempt"])
        self.lost.clear()
        with self.lock:
            self.job = {"set_id": job["set_id"], "attempt": job["attempt"], "status": "processing", "progress": 1}
        try:
            with tempfile.TemporaryDirectory(prefix="aro-") as folder:
                self._process(job, Path(folder))
            logger.info("Trabajo %s terminado", job["set_id"])
        except JobLost:
            logger.info("Trabajo %s: ya no es de este agente", job["set_id"])
        except Exception as exc:  # noqa: BLE001 - cualquier fallo se cuenta al servidor, que decide si se repite
            logger.exception("Trabajo %s fallido", job["set_id"])
            self._report_failure(job, str(exc) or type(exc).__name__)
        finally:
            with self.lock:
                self.job = None
        return True

    def _report_failure(self, job: dict[str, Any], error: str) -> None:
        try:
            self._server("POST", f"/sets/{job['set_id']}/fail", json={"attempt": job["attempt"], "error": error[:500]})
        except (JobLost, JobFailed, httpx.HTTPError):
            logger.warning("No se pudo avisar del fallo: el servidor recuperara el trabajo solo")

    def _process(self, job: dict[str, Any], folder: Path) -> None:
        base = f"/sets/{job['set_id']}"
        source = folder / f"source{job['extension']}"
        source.write_bytes(self._server("GET", f"{base}/audio", params={"attempt": job["attempt"]}).content)
        with source.open("rb") as handle:
            answer = self.studio.post("/api/jobs", data={"model": job["model"]}, files={"file": (source.name, handle)})
        if answer.status_code != 200:
            raise JobFailed(f"AI Stems Studio: {answer.text[:200]}")
        local_id = answer.json()["jobId"]
        try:
            names = self._wait_studio(local_id)
            files = {name: self._fetch(local_id, name, folder) for name in names}
        finally:
            self._forget(local_id)
        if "vocals" in files and len(files) > 1:
            mix_instrumental([path for name, path in files.items() if name != "vocals"], folder / "instrumental.wav")
            files["instrumental"] = folder / "instrumental.wav"
        manifest = {}
        for index, (name, path) in enumerate(files.items()):
            self._progress("uploading", 80 + 18 * index // len(files))
            manifest[name] = sha256(path)
            self._server(
                "PUT", f"{base}/files/{name}", params={"attempt": job["attempt"]},
                make=lambda path=path, digest=manifest[name]: {
                    "content": read_chunks(path),
                    "headers": {"X-Content-SHA256": digest, "Content-Length": str(path.stat().st_size)},
                },
            )
        self._server("POST", f"{base}/complete", json={"attempt": job["attempt"], "files": manifest})

    def _wait_studio(self, local_id: str) -> list[str]:
        failures = 0
        while True:
            if self.stop.wait(POLL_SECONDS) or self.lost.is_set():
                raise JobLost
            try:
                state = self.studio.get(f"/api/jobs/{local_id}").raise_for_status().json()
                failures = 0
            except httpx.HTTPError as exc:
                failures += 1
                if failures > 15:
                    raise JobFailed(f"AI Stems Studio no responde: {exc}") from exc
                continue
            if state["status"] == "completed":
                return state["stems"]
            if state["status"] == "failed":
                raise JobFailed(state["error"] or "La separacion ha fallado")
            self._progress("processing", state["progress"] * 8 // 10)

    def _fetch(self, local_id: str, name: str, folder: Path) -> Path:
        target = folder / f"{name}.wav"
        with self.studio.stream("GET", f"/api/jobs/{local_id}/download/{name}") as response, target.open("wb") as handle:
            response.raise_for_status()
            for chunk in response.iter_bytes(CHUNK):
                handle.write(chunk)
        return target

    def _forget(self, local_id: str) -> None:
        """Borra el trabajo del estudio: los stems ya viven en el servidor. Si sigue en marcha, espera a que acabe."""
        try:
            while self.studio.delete(f"/api/jobs/{local_id}").status_code == 409:
                if self.stop.wait(POLL_SECONDS):
                    return
        except httpx.HTTPError as exc:
            logger.warning("No se pudo borrar el trabajo local %s: %s", local_id, exc)

    def run(self) -> None:
        threading.Thread(target=self.beat_forever, name="heartbeat", daemon=True).start()
        while not self.stop.is_set():
            try:
                worked = self.run_once()
            except Exception as exc:  # noqa: BLE001 - servidor o estudio apagados: se sigue intentando
                logger.warning("Sin trabajo: %s", exc)
                worked = False
            if not worked:
                self.stop.wait(IDLE_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    url, token = os.getenv("ARO_MUSIC_URL", "").rstrip("/"), os.getenv("ARO_MUSIC_AGENT_TOKEN", "")
    if not url or not token:
        raise SystemExit("Faltan ARO_MUSIC_URL y ARO_MUSIC_AGENT_TOKEN en .env")
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    timeout = httpx.Timeout(120, connect=10)
    with (
        httpx.Client(base_url=url, timeout=timeout, headers={"Authorization": f"Bearer {token}"}) as server,
        httpx.Client(base_url=os.getenv("STUDIO_URL", "http://ai-stems:7860"), timeout=timeout) as studio,
    ):
        logger.info("Agente conectado a %s", url)
        Agent(server, studio, os.getenv("ARO_MUSIC_AGENT_NAME") or "iStems", stop).run()


if __name__ == "__main__":
    main()
