"""Stable names and locations for generated league artifacts."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FINISHED_SCHEDULES_DIR = PROJECT_ROOT / "Finished Schedules"
SCHEDULE_SUMMARY_PATH = FINISHED_SCHEDULES_DIR / "Schedule Summary.json"


def _safe_division_name(division: str) -> str:
    """Keep readable names while removing characters invalid on Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*]', "", division)
    return re.sub(r"\s+", " ", cleaned).strip().rstrip(".")


def schedule_pdf_path(division: str) -> Path:
    return FINISHED_SCHEDULES_DIR / f"{_safe_division_name(division)} Schedule.pdf"


def results_pdf_path(division: str) -> Path:
    return FINISHED_SCHEDULES_DIR / f"{_safe_division_name(division)} Results.pdf"


def validate_output_directory(path: Path = FINISHED_SCHEDULES_DIR) -> Path:
    """Refuse cleanup if the configured folder drifts outside the repo root."""
    resolved = path.resolve()
    if resolved.parent != PROJECT_ROOT.resolve() or resolved.name != "Finished Schedules":
        raise RuntimeError(f"refusing to clean unexpected output path: {resolved}")
    return resolved
