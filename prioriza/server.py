import argparse
from io import BytesIO
import json
import logging
import math
from pathlib import Path
from threading import Lock

from flask import Flask, abort, jsonify, request, send_file
from PIL import Image, ImageOps, UnidentifiedImageError
import torch
from ultralytics import YOLO

from .models import Classifier, detect, rank, weights_path
from .review import STATUSES, Store, group_regions, initial_review, public_field

MAX_PIXELS = 20_000_000
MAX_UPLOAD = 16 * 1024 * 1024
BETHESDA = ("", "NILM", "ASC-US", "ASC-H", "LSIL", "HSIL", "SCC", "AGC", "AIS", "Outro")
ADEQUACY = ("", "Satisfatória", "Insatisfatória")


def prepare_image(source, title):
    with Image.open(source, formats=["PNG", "JPEG", "WEBP"]) as original:
        if original.width * original.height > MAX_PIXELS:
            raise ValueError("Use imagens de até 20 megapixels.")
        image = ImageOps.exif_transpose(original).convert("RGB")
        buffer = BytesIO()
        image.save(buffer, format="PNG")
    return title[:120], image.width, image.height, buffer.getvalue()


def review_from(data):
    status, notes = data.get("status"), data.get("notes", "")
    if status not in STATUSES or not isinstance(notes, str) or len(notes) > 4000:
        abort(400, "Classificação ou observações inválidas.")
    return dict(status=status, notes=notes.strip())


def regions_from(data, field, previous):
    regions = data.get("regions")
    if not isinstance(regions, list) or len(regions) > 150:
        abort(400, "Use até 150 regiões por campo.")
    existing = {r["id"]: r for r in previous}
    seen, result = set(), []
    for region in regions:
        if not isinstance(region, dict):
            abort(400, "Região inválida.")
        key, box, title = region.get("id"), region.get("box"), region.get("title")
        if (not isinstance(key, str) or not 1 <= len(key) <= 80 or key in seen
                or not isinstance(title, str) or not 1 <= len(title.strip()) <= 80
                or not isinstance(box, list) or len(box) != 4
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in box)
                or not (0 <= box[0] < box[2] <= field["width"]
                        and 0 <= box[1] < box[3] <= field["height"])):
            abort(400, "Nome ou limites de região inválidos.")
        seen.add(key)
        original = existing.get(key)
        source = original["source"] if original and original["box"] == box else "manual"
        result.append(dict(id=key, box=box, source=source, title=title.strip(),
                           **review_from(region)))
    return result


def create_app(root=Path("local"), device=None):
    app = Flask(__name__, static_folder="web", static_url_path="/static")
    app.config.update(MAX_CONTENT_LENGTH=64 * 1024 * 1024, MAX_FORM_PARTS=36)
    device = device or ("cuda:0" if torch.cuda.is_available() else "cpu")
    store = Store(root / "revisao.sqlite3")
    lock = Lock()
    detector = classifier = None

    for directory in sorted((root / "exemplos").glob("RIVA-*")):
        if directory.is_dir():
            fields = [prepare_image(path, path.stem.replace("campo-", "Campo "))
                      for path in sorted(directory.glob("campo-*.png"))]
            if fields:
                store.create_slide(directory.name, "RIVA", "example-" + directory.name, fields)

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(409)
    @app.errorhandler(413)
    def http_error(error):
        description = "Limite de envio excedido." if error.code == 413 else error.description
        return jsonify(error=description), error.code

    def require_slide(key):
        row = store.slide(key)
        if row is None:
            abort(404, "Lâmina não encontrada.")
        return row

    def require_field(key):
        row = store.field(key)
        if row is None:
            abort(404, "Campo não encontrado.")
        return row

    def payload():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Dados inválidos.")
        return data

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/slides")
    def slides():
        return jsonify(store.slides())

    @app.post("/api/slides")
    def new_slide():
        title = payload().get("title")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
            abort(400, "Informe um identificador de lâmina com até 100 caracteres.")
        return jsonify(id=store.create_slide(title.strip())), 201

    @app.get("/api/slides/<key>")
    def slide(key):
        return jsonify(require_slide(key))

    @app.put("/api/slides/<key>")
    def save_slide(key):
        require_slide(key)
        data = payload()
        bethesda = data.get("bethesda", "")
        adequacy = data.get("adequacy", "")
        if bethesda not in BETHESDA or adequacy not in ADEQUACY:
            abort(400, "Categoria Bethesda ou adequação inválida.")
        review = dict(review_from(data), bethesda=bethesda, adequacy=adequacy)
        if not store.update_slide(key, data.get("revision"), review):
            abort(409, "A lâmina foi alterada em outra aba. Reabra para atualizar.")
        return jsonify(require_slide(key))

    @app.get("/api/slides/<key>/export")
    def export_slide(key):
        data = require_slide(key)
        return send_file(BytesIO(json.dumps(data, ensure_ascii=False, indent=2).encode()),
                         mimetype="application/json", as_attachment=True,
                         download_name=f"revisao-{key}.json")

    @app.post("/api/slides/<key>/fields")
    def upload(key):
        require_slide(key)
        files = request.files.getlist("images")
        if not 1 <= len(files) <= 24:
            abort(400, "Selecione de 1 a 24 imagens.")
        items = []
        for file in files:
            try:
                content = file.stream.read(MAX_UPLOAD + 1)
                if len(content) > MAX_UPLOAD:
                    abort(413)
                items.append(prepare_image(BytesIO(content), file.filename or "Campo"))
            except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
                abort(400, f"Imagem inválida ou grande demais: {file.filename}.")
        return jsonify(ids=store.fields(key, items)), 201

    @app.get("/api/fields/<key>/image")
    def field_image(key):
        return send_file(BytesIO(require_field(key)["image"]), mimetype="image/png",
                         max_age=0)

    @app.put("/api/fields/<key>")
    def save_field(key):
        row = require_field(key)
        data = payload()
        if type(data.get("revision")) is not int:
            abort(400, "Revisão inválida.")
        analysis = json.loads(row["analysis"]) if row["analysis"] else dict(cells=[], ran=False)
        analysis["regions"] = regions_from(data, row, analysis.get("regions", []))
        if not store.update_field(key, data["revision"], review_from(data), analysis):
            abort(409, "O campo foi alterado em outra aba. Reabra para atualizar.")
        return jsonify(public_field(require_field(key)))

    @app.post("/api/fields/<key>/analyze")
    def analyze(key):
        nonlocal detector, classifier
        with lock:
            row = require_field(key)
            previous = json.loads(row["analysis"]) if row["analysis"] else {}
            if previous.get("ran"):
                return jsonify(public_field(row))
            try:
                if detector is None:
                    detector = YOLO(weights_path(root, "detector", 1))
                if classifier is None:
                    classifier = Classifier(weights_path(root, "classifier", 1), device)
                with Image.open(BytesIO(row["image"])) as image:
                    proposals = detect(detector, image, device, 1)
                    regions = rank(classifier.score(image, proposals), "cascade")
                cells = [dict(id=i, box=r.box, center=r.center, abnormal=r.abnormal_score,
                              detector=r.detector_score) for i, r in enumerate(regions, 1)]
            except Exception:
                logging.exception("Falha na inferência")
                return jsonify(error="Falha na análise. Confira os pesos no terminal."), 500
            groups = group_regions(cells, row["width"], row["height"])
            analysis = dict(ran=True, cells=cells, regions=groups + previous.get("regions", []))
            if not store.update_field(key, row["revision"], json.loads(row["review"]), analysis):
                abort(409, "O campo mudou durante a análise. Reabra e tente novamente.")
            return jsonify(public_field(require_field(key)))

    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("local"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--device")
    args = parser.parse_args()
    create_app(args.data, args.device).run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
