from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def make_client(tmp_path: Path) -> TestClient:
    frontend_dist = tmp_path / "frontend-dist"
    frontend_dist.mkdir(parents=True)
    (frontend_dist / "index.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
    settings = Settings(app_data_dir=tmp_path / "data", frontend_dist_dir=frontend_dist)
    return TestClient(create_app(settings))


def test_lists_models(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    response = client.get("/api/models")
    assert response.status_code == 200
    payload = response.json()
    assert any(item["id"] == "htdemucs" for item in payload)
    assert any(item["id"] == "mdx_extra_q" for item in payload)


def test_rejects_invalid_extension(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    response = client.post(
        "/api/jobs",
        data={"model": "htdemucs"},
        files={"file": ("note.txt", b"not audio", "text/plain")},
    )
    assert response.status_code == 400
    assert "soportado" in response.json()["detail"]


def test_missing_job_returns_404(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    response = client.get("/api/jobs/nope")
    assert response.status_code == 404


def test_system_status(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    response = client.get("/api/system")
    assert response.status_code == 200
    assert response.json()["gpuMode"] == "NVIDIA CUDA"
