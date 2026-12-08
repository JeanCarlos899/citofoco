"""Protocolo fixo de priorização em campos, setores e lâminas do RIVA."""
from collections import Counter, defaultdict
from math import ceil

import numpy as np

from .review import sector

ABNORMAL = {"ASCUS", "ASCH", "LSIL", "HSIL", "SCC"}
FIELD_BUDGETS = (.25, .50, .75, 1.0)
REGION_BUDGETS = (1, 3, 5, 9)
METHODS = ("detector", "cascade")


def sample_id(field):
    # As categorias compostas também fazem parte do identificador da amostra.
    return field.rsplit("_", 1)[0]


def reference(annotators, labels=ABNORMAL):
    votes = Counter()
    for points in annotators.values():
        votes.update({sector(p["x"] / 100, p["y"] / 100) for p in points
                      if p["keypointlabels"].replace("-", "").upper() in labels})
    minimum = max(1, ceil(len(annotators) / 2))
    return {"consensus": sorted([list(k) for k, count in votes.items() if count >= minimum]),
            "any": sorted([list(k) for k in votes])}


def predictions(cells, width, height):
    scores = {method: {} for method in METHODS}
    for cell in cells:
        x, y = cell.center
        key = sector(x / width, y / height)
        for method, score in zip(METHODS, (cell.detector_score, cell.abnormal_score), strict=True):
            scores[method][key] = max(score, scores[method].get(key, 0))
    return {
        method: [[*key, score] for key, score in sorted(values.items(),
                                                       key=lambda item: (-item[1], item[0]))]
        for method, values in scores.items()
    }


def counts(fields, method, rule, field_fraction, region_budget, region_method=None):
    region_method = region_method or method
    active = [f for f in fields if f["predictions"][method]]
    ordered = sorted(active, key=lambda f: (-f["predictions"][method][0][2], f["field"]))
    quota = ceil(len(fields) * field_fraction)
    selected = ordered[:quota]
    positive_fields = sum(bool(f["reference"][rule]) for f in fields)
    positive_regions = sum(len(f["reference"][rule]) for f in fields)
    positive_selected = recovered_fields = recovered_regions = shown_regions = 0
    for field in selected:
        expected = {tuple(item) for item in field["reference"][rule]}
        shown = {tuple(item[:2]) for item in field["predictions"][region_method][:region_budget]}
        hits = len(expected & shown)
        positive_selected += bool(expected)
        recovered_fields += bool(hits)
        recovered_regions += hits
        shown_regions += len(shown)
    return dict(fields=len(fields), field_quota=quota, selected_fields=len(selected),
                positive_fields=positive_fields, positive_selected=positive_selected,
                positive_regions=positive_regions, shown_regions=shown_regions,
                recovered_fields=recovered_fields, recovered_regions=recovered_regions)


def summarize(rows):
    result = {key: sum(row[key] for row in rows) for key in rows[0]}
    for key, numerator, denominator in [
        ("field_recall", "positive_selected", "positive_fields"),
        ("field_yield", "positive_selected", "selected_fields"),
        ("localized_field_recall", "recovered_fields", "positive_fields"),
        ("region_recall", "recovered_regions", "positive_regions"),
        ("region_yield", "recovered_regions", "shown_regions"),
    ]:
        result[key] = result[numerator] / result[denominator] if result[denominator] else None
    return result


def paired_interval(a, b, numerator, denominator):
    rng = np.random.default_rng(20261206)
    idx = rng.integers(len(a), size=(2000, len(a)))
    total = np.array([r[denominator] for r in a])[idx].sum(axis=1)
    diff = np.array([y[numerator] - x[numerator] for x, y in zip(a, b, strict=True)])
    valid = total > 0
    if not valid.any():
        return None
    return np.quantile(diff[idx].sum(axis=1)[valid] / total[valid], [.025, .975]).tolist()


def rows_by_slide(fields):
    groups = defaultdict(list)
    for field in fields:
        groups[field["slide"]].append(field)
    for rule in ("consensus", "any"):
        for fraction in FIELD_BUDGETS:
            for budget in REGION_BUDGETS:
                for method in METHODS:
                    yield dict(rule=rule, field_fraction=fraction, region_budget=budget,
                               method=method, slides=list(groups),
                               rows=[counts(group, method, rule, fraction, budget)
                                     for group in groups.values()])
