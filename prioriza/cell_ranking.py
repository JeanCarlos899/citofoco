"""Rankings e curvas de recuperação de centros anotados por orçamento de revisão."""
from dataclasses import dataclass

import numpy as np
from scipy.spatial.distance import cdist

from .models import DETECTOR_CONF

PROPOSAL_FLOOR = .15
PRIMARY_BUDGET = 20
PRIMARY_RADIUS = 36
RADII = (24, PRIMARY_RADIUS, 48)
TARGETS = (.50, .60, .70, .80)
METHODS = (
    "yolo_original", "convnext_original", "yolo_ampliado",
    "convnext_ampliado", "fusao", "fusao_espacial",
    "fusao_original", "fusao_cota_pareada", "fusao_em_etapas",
)


@dataclass(frozen=True)
class Candidate:
    x: float
    y: float
    detection: float
    abnormal: float


def candidates(items):
    return [Candidate(*item) for item in items]


def suppress_near_centers(ordered, radius=20):
    kept = []
    for proposal in ordered:
        if all((p.x - proposal.x)**2 + (p.y - proposal.y)**2 > radius**2 for p in kept):
            kept.append(proposal)
    return kept


def order_regions(regions, fold, method):
    eligible = ([r for r in regions if r.detection >= DETECTOR_CONF[fold]]
                if method.endswith("_original") else regions)
    if method.startswith("yolo"):
        return sorted(eligible, key=lambda r: -r.detection)
    if method.startswith("convnext"):
        return sorted(eligible, key=lambda r: (-r.abnormal, -r.detection))
    if method == "fusao_em_etapas":
        return sorted(eligible, key=lambda r: (r.detection < DETECTOR_CONF[fold],
                                               -(r.abnormal * r.detection), -r.detection))
    ordered = sorted(eligible, key=lambda r: (-(r.abnormal * r.detection), -r.detection))
    if method == "fusao_cota_pareada":
        return ordered[:sum(r.detection >= DETECTOR_CONF[fold] for r in regions)]
    return suppress_near_centers(ordered) if method == "fusao_espacial" else ordered


def hits_by_rank(ordered, points, radius):
    """Vincula cada proposta ao centro mais próximo, inclusive se for NILM.

    Outra proposta para o mesmo centro consome orçamento sem novo acerto.
    O vínculo é independente da posição na fila e a cobertura é monotônica.
    """
    flags = np.zeros(len(ordered), dtype=np.int32)
    if not ordered or not points:
        return flags
    distance = cdist([(r.x, r.y) for r in ordered], [(x, y) for x, y, _ in points])
    nearest = distance.argmin(axis=1)
    seen = set()
    for i, j in enumerate(nearest):
        if distance[i, j] <= radius and points[j][2] != "NILM" and j not in seen:
            flags[i] = 1
            seen.add(j)
    return flags


def aggregate_curve(rankings, points, radius, max_budget=300):
    positives = np.array([sum(label != "NILM" for _, _, label in p) for p in points])
    per_field_hits = np.zeros((len(points), max_budget), dtype=np.int32)
    lengths = np.array([len(items) for items in rankings])
    for i, (ordered, truth) in enumerate(zip(rankings, points, strict=True)):
        hits = np.cumsum(hits_by_rank(ordered[:max_budget], truth, radius))
        if hits.size:
            per_field_hits[i, :hits.size] = hits
            per_field_hits[i, hits.size:] = hits[-1]
    shown = np.minimum(lengths[:, None], np.arange(1, max_budget + 1)).sum(axis=0)
    totals = per_field_hits.sum(axis=0)
    recovered = totals / positives.sum()
    curve = [
        dict(budget=k, shown=int(shown[k - 1]), recovered=int(totals[k - 1]),
             recall=float(recovered[k - 1]), marks_per_field=float(shown[k - 1] / len(points)),
             hits_per_mark=float(totals[k - 1] / shown[k - 1]) if shown[k - 1] else None)
        for k in range(1, max_budget + 1)
    ]
    targets = {str(target): next((row for row in curve if row["recall"] >= target), None)
               for target in TARGETS}
    return dict(positive_cells=int(positives.sum()), curve=curve, targets=targets,
                ceiling=curve[-1]), per_field_hits[:, PRIMARY_BUDGET - 1], positives


def paired_gain(baseline, intervention, positives):
    rng = np.random.default_rng(20261207)
    idx = rng.integers(len(positives), size=(2000, len(positives)))
    delta = (intervention - baseline)[idx].sum(axis=1)
    denominators = positives[idx].sum(axis=1)
    result = np.quantile(delta[denominators > 0] / denominators[denominators > 0], [.025, .975])
    return dict(delta=float((intervention - baseline).sum() / positives.sum()), ci95=result.tolist())
