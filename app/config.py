from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    supported_image_extensions: frozenset[str] = frozenset(
        {".webp", ".jpg", ".jpeg", ".png"}
    )
    max_archive_bytes: int = 512 * 1024 * 1024
    max_archive_count: int = 100
    temp_directory: Path = Path(__import__("tempfile").gettempdir()) / "webp-batch-converter"
