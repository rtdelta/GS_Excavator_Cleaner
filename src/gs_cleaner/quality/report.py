from __future__ import annotations

from pathlib import Path

from gs_cleaner.runtime import write_json


def write_quality_report(path: str | Path, payload: dict) -> None:
    write_json(path, payload)

