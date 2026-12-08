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

from .findings import finding
from .models import Classifier, RETRAINED_DETECTOR_CONF, detect, rank, weights_path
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


def create_app(root=Path("local"), device=None, profile="retrained", database=None):
    app = Flask(__name__, static_folder="web", static_url_path="/static")
    app.config.update(MAX_CONTENT_LENGTH=64 * 1024 * 1024, MAX_FORM_PARTS=36)
    device = device or ("cuda:0" if torch.cuda.is_available() else "cpu")
    weights = root / "weights"
    profiles = {
        "original": (weights_path(root, "detector", 1), weights_path(root, "classifier", 1),
                     "revisao.sqlite3", 832, None),
        "refined": (weights / "refined-detector.pt", weights / "refined-classifier.pt",
                    "revisao-refinada.sqlite3", 960, None),
        "retrained": (weights / "detector-retreinado.pt", weights_path(root, "classifier", 1),
                      "revisao-retreinada.sqlite3", 832, RETRAINED_DETECTOR_CONF),
    }
    detector_path, classifier_path, filename, size, confidence = profiles[profile]
    store = Store(database if database is not None else root / filename)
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

    def require_open_field(analysis):
        if analysis.get("finished"):
            abort(409, "Reabra o campo para fazer alterações.")

    def payload():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Dados inválidos.")
        return data

    @app.get("/")
    @app.get("/laminas/<slide_id>")
    @app.get("/laminas/<slide_id>/campos/<field_id>")
    def index(slide_id=None, field_id=None):
        return app.send_static_file("index.html")

    @app.get("/api/slides")
    def slides():
        return jsonify(store.slides())

    @app.delete("/api/analyses")
    def clear_analyses():
        with lock:
            return jsonify(cleared=store.clear_analyses())

    @app.post("/api/slides")
    def new_slide():
        title = request.form.get("title") if request.mimetype == "multipart/form-data" else payload().get("title")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
            abort(400, "Informe um identificador de lâmina com até 100 caracteres.")
        fields = uploaded_fields(minimum=0) if request.mimetype == "multipart/form-data" else []
        return jsonify(id=store.create_slide(title.strip(), fields=fields)), 201

    @app.delete("/api/slides/<key>")
    def delete_slide(key):
        if not store.delete_slide(key):
            abort(404, "Lâmina não encontrada.")
        return jsonify(deleted=True)

    @app.get("/api/slides/<key>")
    def slide(key):
        return jsonify(require_slide(key))

    @app.put("/api/slides/<key>")
    def save_slide(key):
        current = require_slide(key)
        data = payload()
        bethesda = data.get("bethesda", "")
        adequacy = data.get("adequacy", "")
        if bethesda not in BETHESDA or adequacy not in ADEQUACY:
            abort(400, "Categoria Bethesda ou adequação inválida.")
        review = dict(review_from(data), bethesda=bethesda, adequacy=adequacy)
        if "finished" in current["review"]:
            review["finished"] = current["review"]["finished"]
        if not store.update_slide(key, data.get("revision"), review):
            abort(409, "A lâmina foi alterada em outra aba. Reabra para atualizar.")
        return jsonify(require_slide(key))

    @app.patch("/api/slides/<key>/progress")
    def save_slide_progress(key):
        current = require_slide(key)
        data = payload()
        if type(data.get("finished")) is not bool or type(data.get("revision")) is not int:
            abort(400, "Status da lâmina inválido.")
        review = dict(current["review"], finished=data["finished"])
        if not store.update_slide(key, data["revision"], review):
            abort(409, "A lâmina foi alterada em outra aba. Reabra para atualizar.")
        return jsonify(require_slide(key))

    @app.get("/api/slides/<key>/export")
    def export_slide(key):
        data = require_slide(key)
        return send_file(BytesIO(json.dumps(data, ensure_ascii=False, indent=2).encode()),
                         mimetype="application/json", as_attachment=True,
                         download_name=f"revisao-{key}.json")

    def uploaded_fields(minimum=1):
        files = request.files.getlist("images")
        if not minimum <= len(files) <= 24:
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
        return items

    @app.post("/api/slides/<key>/fields")
    def upload(key):
        require_slide(key)
        return jsonify(ids=store.fields(key, uploaded_fields())), 201

    @app.delete("/api/slides/<slide_id>/fields/<field_id>")
    def delete_field(slide_id, field_id):
        row = require_field(field_id)
        if row["slide_id"] != slide_id:
            abort(404, "Campo não encontrado nesta lâmina.")
        require_open_field(json.loads(row["analysis"] or "{}"))
        if not store.delete_field(slide_id, field_id, row["revision"]):
            abort(409, "O campo foi alterado. Atualize antes de excluir.")
        return jsonify(deleted=True)

    @app.get("/api/fields/<key>/image")
    def field_image(key):
        return send_file(BytesIO(require_field(key)["image"]), mimetype="image/png",
                         max_age=0)

    @app.get("/api/fields/<key>/thumbnail")
    def field_thumbnail(key):
        buffer = BytesIO()
        with Image.open(BytesIO(require_field(key)["image"])) as image:
            image.thumbnail((220, 220))
            image.convert("RGB").save(buffer, format="JPEG", quality=85)
        buffer.seek(0)
        return send_file(buffer, mimetype="image/jpeg", max_age=3600)

    @app.put("/api/fields/<key>")
    def save_field(key):
        row = require_field(key)
        data = payload()
        if type(data.get("revision")) is not int:
            abort(400, "Revisão inválida.")
        analysis = json.loads(row["analysis"]) if row["analysis"] else dict(cells=[], ran=False)
        require_open_field(analysis)
        analysis["regions"] = regions_from(data, row, analysis.get("regions", []))
        if not store.update_field(key, data["revision"], review_from(data), analysis):
            abort(409, "O campo foi alterado em outra aba. Reabra para atualizar.")
        return jsonify(public_field(require_field(key)))

    @app.patch("/api/fields/<key>/review-progress")
    def save_review_progress(key):
        row = require_field(key)
        data = payload()
        analysis = json.loads(row["analysis"]) if row["analysis"] else dict(ran=False, cells=[], regions=[])
        if analysis.get("finished") and not (data.get("finished") is False and set(data) == {"finished", "revision"}):
            require_open_field(analysis)
        review = json.loads(row["review"])
        if "field_note" in data:
            note = data["field_note"]
            if not isinstance(note, str) or len(note) > 4000:
                abort(400, "Observação inválida.")
            review["notes"] = note.strip()
        elif "finished" in data:
            if type(data["finished"]) is not bool:
                abort(400, "Andamento inválido.")
            analysis["finished"] = data["finished"]
        elif "seen" in data:
            index, seen = data.get("region"), data["seen"]
            if type(index) is not int or not 0 <= index < 9 or type(seen) is not bool:
                abort(400, "Região ou andamento inválido.")
            reviewed = set(analysis.get("seen_regions", []))
            if seen:
                reviewed.add(index)
            else:
                reviewed.discard(index)
            analysis["seen_regions"] = sorted(reviewed)
        elif "region" in data:
            index, note = data["region"], data.get("note")
            if type(index) is not int or not 0 <= index < 9 or not isinstance(note, str) or len(note) > 4000:
                abort(400, "Região ou observação inválida.")
            notes = analysis.setdefault("region_notes", {})
            if note.strip():
                notes[str(index)] = note.strip()
            else:
                notes.pop(str(index), None)
        else:
            abort(400, "Informe o andamento ou uma observação.")
        if not store.update_field(key, data.get("revision"), review, analysis):
            abort(409, "O campo mudou em outra aba. Atualize antes de editar.")
        return jsonify(public_field(require_field(key)))

    @app.put("/api/fields/<key>/divisions")
    def save_divisions(key):
        row = require_field(key)
        data = payload()
        divisions = {}
        for axis in ("x", "y"):
            cuts = data.get(axis)
            if not isinstance(cuts, list) or len(cuts) != 2 or any(
                type(v) not in (int, float) or not math.isfinite(v) for v in cuts
            ) or min(cuts[0], cuts[1]-cuts[0], 1-cuts[1]) < .04:
                abort(400, "Divisões inválidas.")
            divisions[axis] = cuts
        analysis = json.loads(row["analysis"]) if row["analysis"] else dict(ran=False, cells=[], regions=[])
        require_open_field(analysis)
        old = analysis.get("divisions", {"x": [1 / 3, 2 / 3], "y": [1 / 3, 2 / 3]})
        changed = {axis: {i for i in range(2) if old[axis][i] != divisions[axis][i]} for axis in divisions}
        analysis["seen_regions"] = [
            index for index in analysis.get("seen_regions", [])
            if not ({index % 3 - 1, index % 3} & changed["x"]
                    or {index // 3 - 1, index // 3} & changed["y"])
        ]
        analysis["divisions"] = divisions
        if not store.update_field(key, data.get("revision"), json.loads(row["review"]), analysis):
            abort(409, "O campo mudou em outra aba. Atualize antes de editar.")
        return jsonify(public_field(require_field(key)))

    @app.put("/api/fields/<key>/findings/<point>")
    def save_finding(key, point):
        row = require_field(key)
        data = payload()
        analysis = json.loads(row["analysis"]) if row["analysis"] else dict(ran=False, cells=[], regions=[])
        require_open_field(analysis)
        try:
            value = finding(point, data, analysis, row["width"], row["height"])
        except ValueError as error:
            abort(400, str(error))
        analysis.setdefault("findings", {})[point] = value
        if not store.update_field(key, data.get("revision"), json.loads(row["review"]), analysis):
            abort(409, "O campo mudou em outra aba. Atualize antes de editar.")
        return jsonify(public_field(require_field(key)))

    @app.post("/api/fields/<key>/analyze")
    def analyze(key):
        nonlocal detector, classifier
        with lock:
            row = require_field(key)
            previous = json.loads(row["analysis"]) if row["analysis"] else {}
            if previous.get("ran"):
                return jsonify(public_field(row))
            require_open_field(previous)
            try:
                if detector is None:
                    detector = YOLO(detector_path)
                if classifier is None:
                    classifier = Classifier(classifier_path, device)
                with Image.open(BytesIO(row["image"])) as image:
                    proposals = detect(detector, image, device, 1, image_size=size, confidence=confidence)
                    regions = rank(classifier.score(image, proposals), "cascade")
                cells = [dict(id=i, box=r.box, center=r.center, abnormal=r.abnormal_score,
                              detector=r.detector_score) for i, r in enumerate(regions, 1)]
            except Exception:
                logging.exception("Falha na inferência")
                return jsonify(error="Falha na análise. Confira os pesos no terminal."), 500
            groups = group_regions(cells, row["width"], row["height"])
            analysis = dict(previous, ran=True, cells=cells, regions=groups + previous.get("regions", []))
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
    parser.add_argument("--profile", choices=("retrained", "original", "refined"), default="retrained")
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    create_app(args.data, args.device, args.profile, args.database).run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
