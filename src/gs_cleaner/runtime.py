from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class StageTimer:
    timing: dict[str, float] = field(default_factory=dict)
    _starts: dict[str, float] = field(default_factory=dict)

    def start(self, name: str) -> None:
        self._starts[name] = time.perf_counter()

    def stop(self, name: str) -> None:
        start = self._starts.pop(name, None)
        if start is not None:
            self.timing[name] = self.timing.get(name, 0.0) + (time.perf_counter() - start)


def ensure_run_dirs(out_dir: str | Path) -> dict[str, Path]:
    root = Path(out_dir)
    dirs = {
        "root": root,
        "masks": root / "masks",
        "diagnostics": root / "diagnostics",
        "reports": root / "reports",
        "renders": root / "renders",
        "cache": root / "cache",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def detect_device(preferred: str = "auto") -> dict[str, Any]:
    info: dict[str, Any] = {"device": "cpu", "gpu_name": None, "cuda_available": False}
    try:
        import torch

        if torch.cuda.is_available() and preferred in {"auto", "cuda", "gpu"}:
            info["device"] = "cuda:0"
            info["cuda_available"] = True
            info["gpu_name"] = torch.cuda.get_device_name(0)
            try:
                info["total_vram_gb"] = round(
                    torch.cuda.get_device_properties(0).total_memory / (1024**3), 3
                )
            except Exception:
                pass
    except Exception:
        pass
    return info


def write_json(path: str | Path, data: dict[str, Any]) -> None:
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

