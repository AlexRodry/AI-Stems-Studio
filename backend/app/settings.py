from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


@dataclass(slots=True)
class Settings:
    app_data_dir: Path = field(default_factory=lambda: Path(os.getenv("APP_DATA_DIR", "data")).resolve())
    frontend_dist_dir: Path = field(
        default_factory=lambda: (Path(__file__).resolve().parents[2] / "frontend" / "dist").resolve()
    )
    max_upload_size_mb: int = field(default_factory=lambda: int(os.getenv("APP_MAX_UPLOAD_MB", "512")))
    allowed_extensions: tuple[str, ...] = (".m4a", ".flac", ".mp3", ".aif", ".aiff", ".wav")

    @property
    def jobs_dir(self) -> Path:
        return self.app_data_dir / "jobs"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
