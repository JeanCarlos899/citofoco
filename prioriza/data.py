import csv
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_manifest(root):
    with (root / "manifest.json").open(encoding="utf-8") as handle:
        fields = json.load(handle)
    ids = {field["id"] for field in fields}
    if len(ids) != len(fields) or any(
        field[key] not in range(1, 6) for field in fields for key in ("detector", "classifier")
    ):
        raise ValueError("Manifesto com IDs duplicados ou folds inválidos.")
    return fields


def annotations(root):
    points = defaultdict(list)
    for row in read_csv(root / "annotations.csv"):
        label = row["bethesda_system"].strip()
        if label == "Negative for intraepithelial lesion":
            label = "NILM"
        if label not in {"NILM", "ASC-US", "ASC-H", "LSIL", "HSIL", "SCC"}:
            raise ValueError(f"Categoria Bethesda desconhecida: {label}")
        points[int(row["image_id"])].append((
            float(row["nucleus_x"]) - 1, float(row["nucleus_y"]) - 1, label
        ))
    return points


def open_field(root, field):
    with Image.open(Path(root) / "images" / field["file"]) as image:
        return image.convert("RGB")
