from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ConversionItemResult:
    original_name: str
    status: str
    output_path: Path | None = None
    message: str = ""
