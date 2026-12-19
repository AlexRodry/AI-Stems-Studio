from __future__ import annotations

import hashlib
import json
import shutil
import wave
from pathlib import Path

import httpx
import pytest

from app import agent as agent_module
from app.agent import Agent

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="necesita ffmpeg")


def make_wav(path: Path, value: int) -> bytes:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(44100)
        wav.writeframes(value.to_bytes(2, "little", signed=True) * 2 * 4410)
    return path.read_bytes()


class Fakes:
    """Servidor y estudio de mentira: guardan lo que hace el agente."""

    def __init__(self, tmp_path: Path, stems: dict[str, int]):
        self.stems = {name: make_wav(tmp_path / f"{name}.wav", value) for name, value in stems.items()}
        self.calls: list[str] = []
        self.files: dict[str, bytes] = {}
        self.manifest: dict | None = None
        self.failure: dict | None = None
        self.upload_errors = 0
        self.studio_status = "completed"
        self.valid = True

    def server(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/stems/agent")
        self.calls.append(path)
        if path == "/claim":
            return httpx.Response(200, json={"job": {"set_id": "s1", "attempt": 2, "model": "htdemucs", "extension": ".mp3"}})
        if path == "/heartbeat":
            return httpx.Response(200, json={"paused": False, "job_valid": self.valid if json.loads(request.content)["job"] else None})
        if path.endswith("/audio"):
            return httpx.Response(200, content=b"cancion")
        if "/files/" in path:
            if self.upload_errors:
                self.upload_errors -= 1
                raise httpx.ConnectError("corte", request=request)
            assert request.url.params["attempt"] == "2"
            assert hashlib.sha256(request.content).hexdigest() == request.headers["x-content-sha256"]
            self.files[path.rsplit("/", 1)[-1]] = request.content
        elif path.endswith("/complete"):
            self.manifest = json.loads(request.content)
        elif path.endswith("/fail"):
            self.failure = json.loads(request.content)
        return httpx.Response(200, json={"ok": True})

    def studio(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(f"{request.method} {path}")
        if path == "/api/system":
            return httpx.Response(200, json={"activeJob": False, "gpuName": "RTX", "vramFreeMb": 1})
        if path == "/api/models":
            return httpx.Response(200, json=[{"id": "htdemucs", "label": "HTDemucs"}])
        if request.method == "POST":
            return httpx.Response(200, json={"jobId": "local"})
        if "/download/" in path:
            return httpx.Response(200, content=self.stems[path.rsplit("/", 1)[-1]])
        return httpx.Response(200, json={"status": self.studio_status, "progress": 50, "stems": list(self.stems), "error": "sin memoria"})


@pytest.fixture
def run(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(agent_module, "POLL_SECONDS", 0)
    monkeypatch.setattr(agent_module, "RETRY_SECONDS", (0, 0))

    def build(stems: dict[str, int]):
        fakes = Fakes(tmp_path, stems)
        server = httpx.Client(transport=httpx.MockTransport(fakes.server), base_url="http://aro")
        studio = httpx.Client(transport=httpx.MockTransport(fakes.studio), base_url="http://studio")
        return fakes, Agent(server, studio, "pc")

    return build


@needs_ffmpeg
def test_uploads_every_stem_plus_the_instrumental(run, tmp_path: Path) -> None:
    fakes, agent = run({"drums": 100, "bass": 200, "vocals": 1000})
    fakes.upload_errors = 2  # un corte de red no pierde el trabajo
    assert agent.run_once()
    assert set(fakes.files) == {"drums", "bass", "vocals", "instrumental"}
    assert fakes.manifest == {"attempt": 2, "files": {n: hashlib.sha256(d).hexdigest() for n, d in fakes.files.items()}}
    assert int.from_bytes(fakes.files["instrumental"][-2:], "little", signed=True) == 300  # batería + bajo, sin voz
    assert fakes.calls[-1].endswith("/complete") and "DELETE /api/jobs/local" in fakes.calls


def test_a_studio_failure_is_reported(run) -> None:
    fakes, agent = run({"vocals": 1})
    fakes.studio_status = "failed"
    assert agent.run_once()
    assert fakes.failure == {"attempt": 2, "error": "sin memoria"} and fakes.manifest is None


def test_a_cancelled_job_is_dropped(run) -> None:
    fakes, agent = run({"vocals": 1})
    fakes.studio_status = "running"
    fakes.valid = False
    agent.job = {"set_id": "s1", "attempt": 2, "status": "processing", "progress": 1}
    agent.beat()
    assert agent.lost.is_set()
    with pytest.raises(agent_module.JobLost):
        agent._wait_studio("local")
    assert fakes.manifest is None and fakes.failure is None
