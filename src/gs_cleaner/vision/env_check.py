from __future__ import annotations

from importlib import metadata
from typing import Any


def _package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except Exception:
        return None


def check_vision_environment(
    *,
    detector_model: str = "IDEA-Research/grounding-dino-tiny",
    sam_model: str = "facebook/sam-vit-base",
    device: str = "auto",
    load_models: bool = False,
) -> dict[str, Any]:
    info: dict[str, Any] = {
        "torch": None,
        "transformers": _package_version("transformers"),
        "cuda_available": False,
        "device": "cpu",
        "gpu_name": None,
        "detector_model": detector_model,
        "sam_model": sam_model,
        "load_models": load_models,
        "model_load": {},
        "errors": [],
    }
    try:
        import torch

        info["torch"] = getattr(torch, "__version__", "unknown")
        info["cuda_available"] = bool(torch.cuda.is_available())
        if device == "auto":
            info["device"] = "cuda:0" if torch.cuda.is_available() else "cpu"
        else:
            info["device"] = device
        if torch.cuda.is_available():
            info["gpu_name"] = torch.cuda.get_device_name(0)
    except Exception as exc:
        info["errors"].append(f"torch: {exc}")
        return info

    try:
        import transformers  # noqa: F401
    except Exception as exc:
        info["errors"].append(f"transformers: {exc}")
        return info

    if not load_models:
        return info

    try:
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        AutoProcessor.from_pretrained(detector_model)
        AutoModelForZeroShotObjectDetection.from_pretrained(detector_model)
        info["model_load"]["detector"] = "ok"
    except Exception as exc:
        info["model_load"]["detector"] = f"failed: {exc}"
        info["errors"].append(f"detector_model: {exc}")

    if sam_model.lower() in {"none", "box", "box_mask", "disabled"}:
        info["model_load"]["sam"] = "skipped_box_mask"
    else:
        try:
            from transformers import SamModel, SamProcessor

            SamProcessor.from_pretrained(sam_model)
            SamModel.from_pretrained(sam_model)
            info["model_load"]["sam"] = "ok"
        except Exception as exc:
            info["model_load"]["sam"] = f"failed: {exc}"
            info["errors"].append(f"sam_model: {exc}")

    return info
