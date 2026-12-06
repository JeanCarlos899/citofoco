import argparse
import logging
from pathlib import Path
from threading import Lock
from time import perf_counter

from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError
import torch
from ultralytics import YOLO

from .data import load_manifest
from .models import Classifier, detect, rank, weights_path

DEMO_FIELDS = (12, 150, 400)
MAX_PIXELS = 20_000_000


def create_app(root=Path("local"), device=None):
    app = Flask(__name__, static_folder="web", static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
    app.config["MAX_FORM_MEMORY_SIZE"] = 512 * 1024
    device = device or ("cuda:0" if torch.cuda.is_available() else "cpu")
    fields = {f["id"]: f for f in load_manifest(root)}
    detectors, classifiers = {}, {}
    lock = Lock()

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/examples")
    def examples():
        return jsonify([dict(id=i, name=f"Campo CRIC {i:03}") for i in DEMO_FIELDS if i in fields])

    @app.get("/api/examples/<int:image_id>")
    def example(image_id):
        if image_id not in fields:
            return jsonify(error="Campo indisponível."), 404
        return send_from_directory(root.resolve() / "images", fields[image_id]["file"])

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="O arquivo ultrapassa 16 MB."), 413

    @app.post("/api/analyze")
    def analyze():
        field_id = request.form.get("example", type=int)
        upload = request.files.get("image")
        field = fields.get(field_id)
        if field is None and not upload:
            return jsonify(error="Selecione uma imagem ou um campo da CRIC."), 400
        try:
            source = root / "images" / field["file"] if field else upload.stream
            with Image.open(source, formats=["PNG", "JPEG", "WEBP"]) as original:
                if original.width * original.height > MAX_PIXELS:
                    return jsonify(error="Use uma imagem de até 20 megapixels."), 400
                image = ImageOps.exif_transpose(original).convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            return jsonify(error="Imagem inválida. Use PNG, JPEG ou WebP."), 400
        df = field["detector"] if field else 1
        cf = field["classifier"] if field else 1
        start = perf_counter()
        try:
            with lock:
                if df not in detectors:
                    detectors[df] = YOLO(weights_path(root, "detector", df))
                if cf not in classifiers:
                    classifiers[cf] = Classifier(weights_path(root, "classifier", cf), device)
                proposals = detect(detectors[df], image, device, df)
                regions = rank(classifiers[cf].score(image, proposals), "cascade")
        except Exception:
            logging.exception("Falha na inferência")
            return jsonify(error="Falha ao analisar o campo. Consulte o terminal da aplicação."), 500
        return jsonify(width=image.width, height=image.height, ms=round((perf_counter()-start)*1000),
                       regions=[dict(id=i, box=r.box, center=r.center, abnormal=r.abnormal_score,
                                     detector=r.detector_score) for i, r in enumerate(regions, 1)])

    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("local"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--device")
    args = parser.parse_args()
    create_app(args.data, args.device).run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
