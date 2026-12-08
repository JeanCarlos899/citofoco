"""Treina YOLO11s Detect ou Pose na mesma partição e com a mesma receita."""
import argparse
from collections import Counter
import json
from pathlib import Path

from PIL import Image
import torch
from ultralytics import YOLO


def prepare(images, split_file, root, task):
    rows = json.loads(split_file.read_text(encoding="utf-8"))
    sizes = Counter(row["split"] for row in rows)
    if sizes != {"train": 280, "val": 40, "test": 80}:
        raise ValueError(f"Divisão inesperada: {sizes}")
    for row in rows:
        split = row["split"]
        source = (images / Path(row["file"]).name).resolve(strict=True)
        image_dir = root / "images" / split
        label_dir = root / "labels" / split
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)
        destination = image_dir / source.name
        if not destination.exists():
            destination.hardlink_to(source)
        with Image.open(source) as image:
            width, height = image.size
        labels = []
        for x, y in sorted({tuple(cell[:2]) for cell in row["cells"]}):
            left, right = max(0, x - 72), min(width, x + 72)
            top, bottom = max(0, y - 72), min(height, y + 72)
            values = (
                (left + right) / (2 * width), (top + bottom) / (2 * height),
                (right - left) / width, (bottom - top) / height,
                min(1, max(0, x / width)), min(1, max(0, y / height)),
            )
            if task == "pose":
                labels.append("0 " + " ".join(f"{value:.7f}" for value in values) + " 2")
            else:
                labels.append("0 " + " ".join(f"{value:.7f}" for value in values[:4]))
        (label_dir / (source.stem + ".txt")).write_text("\n".join(labels), encoding="utf-8")
    config = root / "data.yaml"
    keypoints = "kpt_shape: [1, 3]\nflip_idx: [0]\nkpt_oks_sigmas: [0.12]\n" if task == "pose" else ""
    config.write_text(
        f"path: '{root.resolve().as_posix()}'\n"
        "train: images/train\nval: images/val\ntest: images/test\n"
        f"{keypoints}names: {{0: object}}\n",
        encoding="utf-8",
    )
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, default=Path("images"))
    parser.add_argument("--split", type=Path, default=Path("split.json"))
    parser.add_argument("--workspace", type=Path, default=Path("run"))
    parser.add_argument("--task",choices=("pose","detect"),default="pose")
    parser.add_argument("--init")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch", type=int, default=12)
    args = parser.parse_args()
    torch.set_num_threads(4)
    torch.cuda.set_per_process_memory_fraction(.52)
    cfg = prepare(args.images, args.split, args.workspace / "dataset", args.task)
    default_weights = "yolo11s-pose.pt" if args.task == "pose" else "yolo11s.pt"
    YOLO(args.init or default_weights).train(
        data=str(cfg), imgsz=832, epochs=args.epochs, batch=args.batch, device=0,
        workers=6, project=str(args.workspace.resolve()), name="model", patience=28,
        seed=431, save_period=10, plots=False, degrees=12, translate=.10,
        scale=.25, fliplr=.5, flipud=.5, hsv_h=.018, hsv_s=.30, hsv_v=.24,
        mosaic=.35, close_mosaic=12, optimizer="AdamW", lr0=.001, cos_lr=True,
    )


if __name__ == "__main__":
    main()
