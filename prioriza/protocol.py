import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

METHODS = ("detector", "cascade")
BUDGETS = (5, 10, 20)
PRIMARY_BUDGET = 10
PRIMARY_RADIUS = 36
RADII = (24, PRIMARY_RADIUS, 48)
HIGH_ATTENTION = {"ASC-H", "HSIL", "SCC"}
SEED = 20261206


def measure(regions, points, radius):
    """Assign against all annotated nuclei, including NILM."""
    abnormal = sum(label != "NILM" for _, _, label in points)
    priority = sum(label in HIGH_ATTENTION for _, _, label in points)
    hits = priority_hits = matched = 0
    if regions and points:
        distances = cdist([r.center for r in regions], [(x, y) for x, y, _ in points])
        # The unmatched penalty exceeds the total cost of all valid matches.
        n = len(regions)
        penalty = n + 1.0
        costs = np.where(distances <= radius, distances / radius, 2 * penalty)
        _, indices = linear_sum_assignment(
            np.concatenate([costs, np.full((n, n), penalty)], axis=1))
        labels = [points[i][2] for i in indices if i < len(points)]
        matched = len(labels)
        hits = sum(label != "NILM" for label in labels)
        priority_hits = sum(label in HIGH_ATTENTION for label in labels)
    return dict(regions=len(regions), abnormal=abnormal, hits=hits, priority=priority,
                priority_hits=priority_hits, matched=matched)


def aggregate(rows):
    def fraction(a, b):
        return float(a / b) if b else None

    return dict(
        fields=len(rows),
        positive_fields=sum(r["abnormal"] > 0 for r in rows),
        displayed=sum(r["regions"] for r in rows),
        annotated_abnormal=sum(r["abnormal"] for r in rows),
        hits=sum(r["hits"] for r in rows),
        recall=fraction(sum(r["hits"] for r in rows), sum(r["abnormal"] for r in rows)),
        field_recall=fraction(sum(r["hits"] > 0 for r in rows),
                              sum(r["abnormal"] > 0 for r in rows)),
        yield_per_region=fraction(sum(r["hits"] for r in rows), sum(r["regions"] for r in rows)),
        priority_recall=fraction(sum(r["priority_hits"] for r in rows),
                                 sum(r["priority"] for r in rows)),
        unmatched=sum(r["regions"] - r["matched"] for r in rows),
    )


def paired_interval(baseline, cascade, replicates=2000):
    if [r["id"] for r in baseline] != [r["id"] for r in cascade]:
        raise ValueError("O bootstrap requer os mesmos campos na mesma ordem.")
    rng = np.random.default_rng(SEED)
    idx = rng.integers(len(baseline), size=(replicates, len(baseline)))
    total = np.array([r["abnormal"] for r in baseline])[idx].sum(axis=1)
    difference = np.array([c["hits"] - b["hits"] for b, c in zip(baseline, cascade, strict=True)])
    valid = total > 0
    return np.quantile(difference[idx].sum(axis=1)[valid] / total[valid],
                       [0.025, 0.975]).tolist() if valid.any() else None
