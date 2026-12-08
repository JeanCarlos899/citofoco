"""Gera o arquivo de predições da cascata no depósito RIVA v1."""
import argparse
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
import torch
from ultralytics import YOLO

from prioriza.models import Classifier, RETRAINED_DETECTOR_CONF, detect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--riva", type=Path, default=Path("local/riva-completa.zip"))
    parser.add_argument("--weights", type=Path, default=Path("local/weights"))
    parser.add_argument("--out", type=Path, default=Path("local/predicoes-riva.jsonl"))
    parser.add_argument("--device", default="cuda:0" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()
    detector = YOLO(args.weights / "detector-retreinado.pt")
    classifier = Classifier(args.weights / "classifier-1.pt", args.device)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.out.with_suffix(".tmp")
    with ZipFile(args.riva) as archive, temporary.open("w", encoding="utf-8") as output:
        paths = sorted(path for path in archive.namelist()
                       if path.startswith("images/") and path.endswith(".png"))
        if len(paths) != 959:
            raise ValueError("O depósito RIVA v1 deve conter 959 campos.")
        for index, path in enumerate(paths, start=1):
            with Image.open(BytesIO(archive.read(path))) as source:
                image = source.convert("RGB")
            proposals = detect(detector, image, args.device, 1, confidence=RETRAINED_DETECTOR_CONF)
            cells = [[*region.center, region.detector_score, region.abnormal_score]
                     for region in classifier.score(image, proposals)]
            output.write(json.dumps(dict(index=index, cells=cells)) + "\n")
            if index % 100 == 0 or index == len(paths):
                print(f"{index}/{len(paths)}", flush=True)
    temporary.replace(args.out)


if __name__ == "__main__":
    main()
