from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torchvision.models import convnext_tiny
from ultralytics import YOLO

DETECTOR_OPTIONS = dict(imgsz=832, iou=0.70, max_det=300)
DETECTOR_CONF = {1: 0.35, 2: 0.50, 3: 0.50, 4: 0.35, 5: 0.50}
RETRAINED_DETECTOR_CONF = 0.4864398241043091
CROP_SIZE = 224


@dataclass(frozen=True)
class Region:
    box: tuple[float, float, float, float]
    detector_score: float
    abnormal_score: float = 0.0

    @property
    def center(self):
        x1, y1, x2, y2 = self.box
        return (x1 + x2) / 2, (y1 + y2) / 2


def crop_region(image, center):
    left, top = (round(value) - CROP_SIZE // 2 for value in center)
    right, bottom = left + CROP_SIZE, top + CROP_SIZE
    x, y = max(0, left), max(0, top)
    crop = Image.new("RGB", (CROP_SIZE, CROP_SIZE), "white")
    crop.paste(image.crop((x, y, min(image.width, right), min(image.height, bottom))),
               (x - left, y - top))
    return crop


def detect(model, image, device, fold, image_size=None, confidence=None):
    options = DETECTOR_OPTIONS if image_size is None else dict(DETECTOR_OPTIONS, imgsz=image_size)
    threshold = DETECTOR_CONF[fold] if confidence is None else confidence
    result = model.predict(image, device=device, verbose=False, conf=threshold, **options)[0]
    return [Region(tuple(box), score) for box, score in
            zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), strict=True)]


class Classifier:
    def __init__(self, path, device):
        # Checkpoints are local artifacts supplied by the project authors.
        payload = torch.load(path, map_location="cpu", weights_only=False)
        if "nomes_classes" in payload:
            labels = payload["nomes_classes"]
            self.abnormal_index = labels.index("anormal")
            classes = len(labels)
            state = payload.get("estado_modelo", payload.get("model_state"))
        else:
            self.abnormal_index = payload["index"]
            classes = 2
            state = payload["state"]
        self.device = device
        self.mean = torch.tensor([0.485, 0.456, 0.406], device=device)
        self.std = torch.tensor([0.229, 0.224, 0.225], device=device)
        self.model = convnext_tiny(weights=None, num_classes=classes)
        self.model.load_state_dict(state)
        self.model.to(device, memory_format=torch.channels_last).eval()

    @torch.inference_mode()
    def score(self, image, proposals):
        ranked = []
        for offset in range(0, len(proposals), 32):
            batch = proposals[offset:offset + 32]
            pixels = np.stack([np.asarray(crop_region(image, r.center)) for r in batch])
            tensor = torch.from_numpy(pixels).to(self.device, dtype=torch.float32)
            tensor = ((tensor / 255 - self.mean) / self.std).permute(0, 3, 1, 2)
            scores = self.model(tensor).softmax(1)[:, self.abnormal_index].tolist()
            ranked.extend(Region(r.box, r.detector_score, score)
                          for r, score in zip(batch, scores, strict=True))
        return ranked


def weights_path(root: Path, model: str, fold: int):
    return root / "weights" / f"{model}-{fold}.pt"


def rank(regions, method):
    if method == "detector":
        return sorted(regions, key=lambda r: -r.detector_score)
    return sorted(regions, key=lambda r: (-r.abnormal_score, -r.detector_score))
