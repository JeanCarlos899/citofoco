"""Reavalia os campos e setores da RIVA com a cascata de novos detectores."""
import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from prioriza.review import sector
from scripts.avaliar_efetividade import proposed_scores
from scripts.avaliar_primeiro_campo import analyze, load_groups
from scripts.avaliar_setores import evaluate


def load_prediction(path, fields):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if sorted(row["index"] for row in rows) != list(range(1, len(fields)+1)):
        raise ValueError("Índices externos ausentes ou repetidos.")
    return {fields[row["index"]-1]: row["cells"] for row in rows}


def evaluate_riva(groups, predictions):
    method_groups = {}
    for group, rows in groups.items():
        updated = []
        for row in rows:
            cells = predictions[row["field"]]
            counts = Counter(sector(x/1024,y/1024) for x,y,*_ in cells)
            density = [[*xy,count] for xy,count in sorted(counts.items(),key=lambda item:(-item[1], item[0]))]
            updated.append(dict(row,count=len(cells),detector=density,cascata=proposed_scores(cells,3)))
        method_groups[group]=updated
    return analyze(method_groups),evaluate(method_groups)


def summarize(fields,sectors):
    return dict(
        fields=dict(groups=fields["positive"],mean=fields["rank"]["cascata"],
                    first=fields["coverage"]["cascata"][0],paired=fields["paired"],
                    rank=fields["rank"],coverage=fields["coverage"],localized=fields["localized"],contrasts=fields["contrasts"]),
        sectors=dict(n=sectors["n"],mean=sectors["summary"]["cascata"]["mean"],
                     first=sectors["summary"]["cascata"]["top"][0],paired=sectors["fields"],
                     summary=sectors["summary"],contrasts=sectors["contrasts"]),
    )


def difference(original, candidate):
    rng=np.random.default_rng(431)
    field_delta=np.array([a["cascata"]-b["cascata"] for a,b in zip(
        original["fields"]["paired"],candidate["fields"]["paired"],strict=True)])
    idx=rng.integers(len(field_delta),size=(10000,len(field_delta)))
    orig=original["sectors"]["paired"]
    new=candidate["sectors"]["paired"]
    assert [row["field"] for row in orig] == [row["field"] for row in new]
    groups, inv=np.unique([row["field"].rsplit("_",1)[0] for row in orig],return_inverse=True)
    delta=np.array([a["cascata"]-b["cascata"] for a,b in zip(orig,new,strict=True)])
    sums=np.bincount(inv,weights=delta)
    weights=np.bincount(inv)
    cluster=rng.integers(len(groups),size=(10000,len(groups)))
    return dict(
        field_gain=float(field_delta.mean()),field_ci95=np.quantile(field_delta[idx].mean(axis=1),[.025,.975]).tolist(),
        sector_gain=float(delta.mean()),sector_ci95=np.quantile(sums[cluster].sum(axis=1)/weights[cluster].sum(axis=1),[.025,.975]).tolist(),
    )


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pose",type=Path)
    parser.add_argument("--heatmap",type=Path)
    parser.add_argument("--control",type=Path)
    parser.add_argument("--variant",type=Path,action="append",default=[])
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    with ZipFile("local/riva-completa.zip") as archive:
        fields=[Path(name).stem for name in sorted(archive.namelist()) if name.startswith("images/") and name.endswith(".png")]
    groups=load_groups()
    original=summarize(analyze(groups),evaluate(groups))
    result={"yolo_detect":original}
    paths = {"yolo_pose":args.pose,"mapa_de_centros":args.heatmap}
    if args.control:
        paths["yolo_detect_retreinado"] = args.control
    paths.update({path.stem:path for path in args.variant})
    for name,path in paths.items():
        if path is None:
            continue
        detections=load_prediction(path,fields)
        comparison=summarize(*evaluate_riva(groups,detections))
        comparison["gain_vs_original"]=difference(original,comparison)
        comparison["example_HSIL_32_5"]=detections["HSIL_32_5"]
        comparison["average_n_detections"]=float(np.mean([len(value) for value in detections.values()]))
        result[name]=comparison
    for report in result.values():
        report["fields"].pop("paired")
        report["sectors"].pop("paired")
    args.out.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print({name:(data["fields"]["mean"],data["fields"]["first"],data["sectors"]["mean"],data["sectors"]["first"]) for name,data in result.items()})


if __name__=="__main__":
    main()
