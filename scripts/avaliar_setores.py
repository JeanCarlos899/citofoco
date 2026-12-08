"""Compara a ordem dos nove setores nos mesmos campos positivos da RIVA."""
import json
from math import comb

import numpy as np

from scripts.avaliar_primeiro_campo import DATA, load_groups


GRID = [(x, y) for x in range(3) for y in range(3)]
METHODS = ("detector", "cascata")


def order_sectors(row, method):
    scores = {(x, y): score for x, y, score in row[method]}
    return sorted(GRID, key=lambda key: (-scores.get(key, 0), key))


def evaluate(groups):
    fields, cluster_ids = [], []
    for group, rows in sorted(groups.items()):
        for row in rows:
            positive = {tuple(key) for key in row["targets"]}
            if not positive:
                continue
            ranks = {method: next(i for i, key in enumerate(order_sectors(row, method), 1)
                                  if key in positive) for method in METHODS}
            fields.append(dict(field=row["field"], sectors=len(positive), **ranks))
            cluster_ids.append(group)
    n = np.array([r["sectors"] for r in fields])
    values = {method: np.array([r[method] for r in fields]) for method in METHODS}
    summary = {"sorteio": dict(mean=float((10/(n+1)).mean()), top=[
        float(np.mean([1-comb(9-int(m), k)/comb(9, k) for m in n])) for k in (1,2,3)])}
    for method, ranks in values.items():
        summary[method] = dict(mean=float(ranks.mean()), top=[
            float((ranks <= k).mean()) for k in (1,2,3)], hits=[
            int((ranks <= k).sum()) for k in (1,2,3)])

    clusters, inverse = np.unique(cluster_ids, return_inverse=True)
    weights = np.bincount(inverse)
    samples = np.random.default_rng(431).integers(len(clusters), size=(10_000,len(clusters)))
    contrasts = {}
    for name, baseline in [("detector",values["detector"]), ("sorteio",10/(n+1))]:
        difference = baseline-values["cascata"]
        gain = np.bincount(inverse, weights=difference)
        boot = gain[samples].sum(axis=1)/weights[samples].sum(axis=1)
        contrasts[name] = dict(gain=float(difference.mean()), ci95=np.quantile(boot,[.025,.975]).tolist())
    return dict(n=len(fields), groups=len(clusters), summary=summary, contrasts=contrasts, fields=fields)


if __name__ == "__main__":
    result = evaluate(load_groups())
    (DATA/"prioridade-setores.json").write_text(json.dumps(result,indent=2)+"\n")
    print({key:value for key,value in result.items() if key!="fields"})
    print(next(r for r in result["fields"] if r["cascata"]>=4 and r["detector"]==1 and r["sectors"]==1))
