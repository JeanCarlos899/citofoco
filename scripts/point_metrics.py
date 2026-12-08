"""Metricas de detecao pontual em coordenadas nativas."""
import numpy as np


def ranked_events(truth, predictions, radius):
    """Pareia em ordem de escore, com no máximo um acerto por centro de referência."""
    events = []
    total = sum(map(len, truth.values()))
    for field, points in truth.items():
        centers = np.asarray(points, dtype=np.float32).reshape(-1, 2)
        used = np.zeros(len(centers), dtype=bool)
        for x, y, score in sorted(predictions[field], key=lambda row: -row[2]):
            squared_distance = ((centers - (x, y)) ** 2).sum(axis=1)
            in_radius = squared_distance <= radius**2
            available = np.flatnonzero(in_radius & ~used)
            correct = len(available) > 0
            if correct:
                closest = available[np.argmin(squared_distance[available])]
                used[closest] = True
            duplicate = not correct and in_radius.any()
            error = float(np.sqrt(squared_distance[closest])) if correct else np.nan
            events.append((float(score), int(correct), int(duplicate), error))
    return total, np.asarray(sorted(events, key=lambda row: -row[0]), dtype=np.float64).reshape(-1,4)


def summarize(total, events, threshold):
    count = int((events[:,0] >= threshold).sum())
    true = int(events[:count,1].sum())
    duplicate = int(events[:count,2].sum())
    precision = true / max(1, count)
    recall = true / total
    errors = events[:count,3][events[:count,1].astype(bool)]
    return dict(
        threshold=float(threshold), precision=precision, recall=recall,
        f1=2 * true / max(1, count + total), predictions=count, reference=total,
        true_positives=true, false_positives=count-true,
        duplicates=duplicate, isolated_false_positives=count-true-duplicate,
        median_error_px=float(np.median(errors)) if len(errors) else None,
        p90_error_px=float(np.quantile(errors,.90)) if len(errors) else None,
    )


def point_ap(total, events):
    true = np.cumsum(events[:,1])
    if len(true) == 0:
        return 0.
    precision = true / np.arange(1, len(true)+1)
    envelope = np.maximum.accumulate(precision[::-1])[::-1]
    return float(np.dot(envelope, events[:,1]) / total)


def calibrate(total, events):
    if len(events) == 0:
        return 1.
    ends = np.r_[np.flatnonzero(events[:-1,0] != events[1:,0]),len(events)-1]
    f1 = 2 * np.cumsum(events[:,1])[ends] / (total + ends + 1)
    return float(events[ends[np.argmax(f1)],0])


def split_truth(rows, split):
    return {
        row["file"].rsplit("/",1)[-1]: sorted({tuple(c[:2]) for c in row["cells"]})
        for row in rows if row["split"] == split
    }


def evaluate(truth, predictions, threshold, radii=(12,20,32)):
    return {
        str(radius): dict(ap=point_ap(total, events), **summarize(total, events, threshold))
        for radius in radii for total, events in [ranked_events(truth, predictions, radius)]
    }
