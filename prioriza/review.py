"""Regras espaciais e armazenamento local do espaço de revisão."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

STATUSES = ("pendente", "normal", "anormal", "inconclusivo")


def initial_review():
    return {"status": "pendente", "notes": ""}


def identifier():
    return uuid4().hex


def sector(x, y):
    return min(2, max(0, int(x * 3))), min(2, max(0, int(y * 3)))


def group_regions(cells, width, height):
    """Agrupa centros em setores disjuntos e ajusta a área ao conteúdo."""
    buckets = {}
    for cell in cells:
        x, y = cell["center"]
        key = sector(x / width, y / height)
        buckets.setdefault(key, []).append(cell)
    regions = []
    for (col, row), group in buckets.items():
        left, right = width * col / 3, width * (col + 1) / 3
        top, bottom = height * row / 3, height * (row + 1) / 3
        box = [
            max(left, min(c["box"][0] for c in group) - 12),
            max(top, min(c["box"][1] for c in group) - 12),
            min(right, max(c["box"][2] for c in group) + 12),
            min(bottom, max(c["box"][3] for c in group) + 12),
        ]
        regions.append(dict(id=identifier(), box=box, source="automática", **initial_review(),
                            score=max(c["abnormal"] for c in group)))
    regions.sort(key=lambda r: -r["score"])
    return [dict(region, title=f"Região {index}") for index, region in enumerate(regions, 1)]


def public_field(row):
    return dict(id=row["id"], title=row["title"], width=row["width"], height=row["height"],
                analysis=json.loads(row["analysis"]) if row["analysis"] else None,
                review=json.loads(row["review"]), revision=row["revision"])


class Store:
    def __init__(self, file):
        file.parent.mkdir(parents=True, exist_ok=True)
        self.file = file
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS slide (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL,
                    review TEXT NOT NULL, created TEXT NOT NULL, revision INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS field (
                    id TEXT PRIMARY KEY, slide_id TEXT NOT NULL REFERENCES slide(id),
                    title TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
                    image BLOB NOT NULL, analysis TEXT, review TEXT NOT NULL,
                    revision INTEGER DEFAULT 0
                );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.file, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("PRAGMA foreign_keys=ON")
                yield db
        finally:
            db.close()

    def create_slide(self, title, source="local", slide_id=None, fields=()):
        slide_id = slide_id or identifier()
        with self.connect() as db:
            result = db.execute("INSERT OR IGNORE INTO slide VALUES (?, ?, ?, ?, ?, 0)",
                                (slide_id, title, source, json.dumps(initial_review()),
                                 datetime.now(timezone.utc).isoformat()))
            if result.rowcount:
                self._insert_fields(db, slide_id, fields)
        return slide_id

    def _insert_fields(self, db, slide_id, fields):
        ids = []
        for title, width, height, image in fields:
            field_id = identifier()
            db.execute("""INSERT INTO field (id,slide_id,title,width,height,image,review)
                          VALUES (?,?,?,?,?,?,?)""",
                       (field_id, slide_id, title, width, height, image,
                        json.dumps(initial_review())))
            ids.append(field_id)
        return ids

    def fields(self, slide_id, items):
        with self.connect() as db:
            return self._insert_fields(db, slide_id, items)

    def slides(self):
        with self.connect() as db:
            rows = db.execute("""SELECT slide.*, COUNT(field.id) AS fields
                                 FROM slide LEFT JOIN field ON field.slide_id=slide.id
                                 GROUP BY slide.id ORDER BY source, created DESC""").fetchall()
        return [dict(id=r["id"], title=r["title"], source=r["source"], fields=r["fields"],
                     review=json.loads(r["review"])) for r in rows]

    def slide(self, slide_id):
        with self.connect() as db:
            slide = db.execute("SELECT * FROM slide WHERE id=?", (slide_id,)).fetchone()
            if slide is None:
                return None
            rows = db.execute("""SELECT id,title,width,height,analysis,review,revision
                                 FROM field WHERE slide_id=? ORDER BY rowid""",
                              (slide_id,)).fetchall()
        return dict(id=slide["id"], title=slide["title"], source=slide["source"],
                    review=json.loads(slide["review"]), revision=slide["revision"],
                    fields=[public_field(r) for r in rows])

    def field(self, field_id):
        with self.connect() as db:
            return db.execute("SELECT * FROM field WHERE id=?", (field_id,)).fetchone()

    def update_slide(self, slide_id, revision, review):
        with self.connect() as db:
            return db.execute("UPDATE slide SET review=?, revision=revision+1 WHERE id=? AND revision=?",
                              (json.dumps(review), slide_id, revision)).rowcount == 1

    def update_field(self, field_id, revision, review, analysis):
        with self.connect() as db:
            return db.execute("""UPDATE field SET review=?, analysis=?, revision=revision+1
                                 WHERE id=? AND revision=?""",
                              (json.dumps(review), json.dumps(analysis) if analysis else None,
                               field_id, revision)).rowcount == 1
