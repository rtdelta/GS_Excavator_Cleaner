from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from gs_cleaner.vision.segmenter import (
    SegmenterContext,
    SegmenterOutput,
    SegmenterUnavailable,
)


class HfGroundedSamSegmenter:
    """Hugging Face GroundingDINO + SAM backend.

    This backend is optional. It is loaded only when requested from the CLI, so
    the core geometry pipeline does not depend on torch/transformers/model weights.
    """

    name = "hf_grounded_sam"

    def __init__(
        self,
        detector_model: str = "IDEA-Research/grounding-dino-tiny",
        sam_model: str = "facebook/sam-vit-base",
        device: str = "auto",
        box_threshold: float = 0.30,
        text_threshold: float = 0.25,
        retry_box_thresholds: str | list[float] | None = None,
        retry_text_thresholds: str | list[float] | None = None,
        max_boxes: int = 6,
    ) -> None:
        try:
            import torch
            from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
        except Exception as exc:  # pragma: no cover - optional heavy dependency
            raise SegmenterUnavailable(
                "hf_grounded_sam requires torch and transformers. "
                "Install the vision environment before using this backend."
            ) from exc

        self.torch = torch
        if device == "auto":
            self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device
        self.detector_processor = AutoProcessor.from_pretrained(detector_model)
        self.detector = AutoModelForZeroShotObjectDetection.from_pretrained(
            detector_model
        ).to(self.device)
        self.sam_processor = None
        self.sam = None
        self.use_box_mask = sam_model.lower() in {"none", "box", "box_mask", "disabled"}
        if not self.use_box_mask:
            try:
                from transformers import SamModel, SamProcessor
            except Exception as exc:  # pragma: no cover - optional heavy dependency
                raise SegmenterUnavailable("SAM requires transformers SAM classes.") from exc
            self.sam_processor = SamProcessor.from_pretrained(sam_model)
            self.sam = SamModel.from_pretrained(sam_model).to(self.device)
        self.box_threshold = float(box_threshold)
        self.text_threshold = float(text_threshold)
        self.retry_box_thresholds = self._parse_thresholds(retry_box_thresholds)
        self.retry_text_thresholds = self._parse_thresholds(retry_text_thresholds)
        self.max_boxes = int(max_boxes)
        self.detector_model = detector_model
        self.sam_model = sam_model

    @staticmethod
    def _parse_thresholds(value: str | list[float] | None) -> list[float]:
        if value is None:
            return []
        if isinstance(value, str):
            if not value.strip():
                return []
            return [float(item.strip()) for item in value.split(",") if item.strip()]
        return [float(item) for item in value]

    def _threshold_attempts(self) -> list[tuple[float, float]]:
        attempts = [(self.box_threshold, self.text_threshold)]
        retry_boxes = self.retry_box_thresholds or [
            max(0.05, self.box_threshold * 0.75),
            max(0.05, self.box_threshold * 0.50),
        ]
        retry_text = self.retry_text_thresholds or [
            max(0.05, self.text_threshold * 0.75),
            max(0.05, self.text_threshold * 0.50),
        ]
        for i, box_value in enumerate(retry_boxes):
            text_value = retry_text[min(i, len(retry_text) - 1)] if retry_text else self.text_threshold
            pair = (float(box_value), float(text_value))
            if pair not in attempts:
                attempts.append(pair)
        return attempts

    def _detect(
        self,
        image: Image.Image,
        prompts: list[str],
        box_threshold: float,
        text_threshold: float,
    ):
        labels = [prompt.strip() for prompt in prompts if prompt.strip()]
        if not labels:
            labels = ["excavator"]
        text_labels = [labels]
        inputs = self.detector_processor(
            images=image,
            text=text_labels,
            return_tensors="pt",
        ).to(self.device)
        with self.torch.no_grad():
            outputs = self.detector(**inputs)
        post_process = self.detector_processor.post_process_grounded_object_detection
        signature = inspect.signature(post_process)
        if "box_threshold" in signature.parameters:
            results = post_process(
                outputs,
                inputs.input_ids,
                box_threshold=box_threshold,
                text_threshold=text_threshold,
                target_sizes=[image.size[::-1]],
            )
        else:
            results = post_process(
                outputs,
                inputs.input_ids,
                threshold=box_threshold,
                text_threshold=text_threshold,
                target_sizes=[image.size[::-1]],
                text_labels=text_labels,
            )
        result = results[0]
        boxes = result["boxes"]
        scores = result["scores"]
        labels_out = result.get("labels", [])
        if len(boxes) == 0:
            return boxes, scores, labels_out
        order = self.torch.argsort(scores, descending=True)
        if self.max_boxes > 0:
            order = order[: self.max_boxes]
        return boxes[order], scores[order], [labels_out[int(i)] for i in order.tolist()]

    def _segment_boxes(self, image: Image.Image, boxes) -> tuple[np.ndarray, float | None]:
        if len(boxes) == 0:
            return np.zeros((image.height, image.width), dtype=bool), None
        if self.use_box_mask:
            mask = np.zeros((image.height, image.width), dtype=bool)
            for box in boxes.detach().cpu().tolist():
                x0, y0, x1, y1 = [int(round(v)) for v in box]
                x0 = max(0, min(image.width, x0))
                x1 = max(0, min(image.width, x1))
                y0 = max(0, min(image.height, y0))
                y1 = max(0, min(image.height, y1))
                if x1 > x0 and y1 > y0:
                    mask[y0:y1, x0:x1] = True
            return mask, None
        if self.sam_processor is None or self.sam is None:
            raise RuntimeError("SAM model is not initialized")
        box_list = boxes.detach().cpu().tolist()
        inputs = self.sam_processor(
            image,
            input_boxes=[box_list],
            return_tensors="pt",
        ).to(self.device)
        with self.torch.no_grad():
            outputs = self.sam(**inputs, multimask_output=False)
        masks = self.sam_processor.image_processor.post_process_masks(
            outputs.pred_masks.detach().cpu(),
            inputs["original_sizes"].detach().cpu(),
            inputs["reshaped_input_sizes"].detach().cpu(),
        )[0]
        mask_array = masks.numpy()
        if mask_array.ndim == 4:
            merged = mask_array.any(axis=(0, 1))
        elif mask_array.ndim == 3:
            merged = mask_array.any(axis=0)
        else:
            merged = mask_array.astype(bool)
        score = None
        if hasattr(outputs, "iou_scores"):
            score = float(outputs.iou_scores.detach().cpu().max().item())
        return merged.astype(bool), score

    def segment_view(self, context: SegmenterContext) -> SegmenterOutput:
        if context.image_path is None or not Path(context.image_path).exists():
            raise FileNotFoundError(f"RGB image is required for {self.name}: {context.image_path}")
        image = Image.open(context.image_path).convert("RGB")
        attempts: list[dict[str, Any]] = []
        boxes = scores = labels = None
        selected_attempt = None
        for attempt_index, (box_threshold, text_threshold) in enumerate(self._threshold_attempts()):
            boxes, scores, labels = self._detect(
                image,
                context.prompts,
                box_threshold=box_threshold,
                text_threshold=text_threshold,
            )
            attempt_info = {
                "attempt": attempt_index,
                "box_threshold": box_threshold,
                "text_threshold": text_threshold,
                "boxes": int(len(boxes)),
                "scores": scores.detach().cpu().tolist() if len(scores) else [],
            }
            attempts.append(attempt_info)
            if len(boxes) > 0:
                selected_attempt = attempt_index
                break
        if boxes is None or scores is None or labels is None:
            raise RuntimeError("Detector did not run")
        mask, sam_score = self._segment_boxes(image, boxes)
        score = float(scores.max().item()) if len(scores) else sam_score
        return SegmenterOutput(
            mask=mask,
            score=score,
            boxes=boxes.detach().cpu().tolist() if len(boxes) else [],
            labels=[str(label) for label in labels],
            metadata={
                "detector_model": self.detector_model,
                "sam_model": self.sam_model,
                "use_box_mask": self.use_box_mask,
                "device": self.device,
                "box_threshold": self.box_threshold,
                "text_threshold": self.text_threshold,
                "retry_box_thresholds": self.retry_box_thresholds,
                "retry_text_thresholds": self.retry_text_thresholds,
                "selected_attempt": selected_attempt,
                "detection_attempts": attempts,
            },
        )
