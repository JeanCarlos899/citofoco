"""Anotações celulares do especialista. As propostas do modelo permanecem imutáveis."""
import math
import re

CLASSES = ("NILM", "ASC-US", "LSIL", "ASC-H", "HSIL", "SCC")


def finding(key, data, analysis, width, height):
    cells = {str(c["id"]): c for c in analysis.get("cells", [])}
    if key not in cells and not re.fullmatch(r"manual-[a-f0-9-]{36}", key):
        raise ValueError("Identificador de célula inválido.")
    center = data.get("center")
    if not isinstance(center, list) or len(center) != 2 or any(
        type(n) not in (int, float) or not math.isfinite(n) or not 0 <= n < limit
        for n, limit in zip(center, (width, height))
    ):
        raise ValueError("Centro fora do campo.")
    label, note = data.get("label"), data.get("note", "")
    if label not in ("", *CLASSES) or not isinstance(note, str) or len(note) > 4000:
        raise ValueError("Classe ou anotação inválida.")
    return dict(center=center, label=label, note=note.strip(), source="detector" if key in cells else "manual")

