"""Seleciona pós-processamento pontual com proteção para núcleos vizinhos."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch

if __package__:
    from .avaliar_detector_pontual import yolo_points
    from .point_metrics import calibrate, evaluate, point_ap, ranked_events, split_truth
    from .treinar_mapa_centros import Images, loader, load_model, predict
else:
    from measure import yolo_points
    from point_metrics import calibrate, evaluate, point_ap, ranked_events, split_truth
    from peaks import Images, loader, load_model, predict


def suppress(points, separation):
    if separation <= 0 or len(points) < 2:
        return points
    ordered = np.asarray(sorted(points,key=lambda row:-row[2]))
    selected = []
    remaining = np.ones(len(ordered),dtype=bool)
    for i,point in enumerate(ordered):
        if remaining[i]:
            selected.append(point.tolist())
            remaining[i+1:] &= ((ordered[i+1:,:2]-point[:2])**2).sum(axis=1)>=separation**2
    return selected


def neighbor_recovery(truth, predictions, threshold, radius=20, pair_distance=32):
    found = pair_count = 0
    for field, landmarks in truth.items():
        if len(landmarks)<2:
            continue
        coordinates = np.asarray(landmarks)
        distance = ((coordinates[:,None,:]-coordinates[None,:,:])**2).sum(axis=2)
        left,right = np.where(np.triu(distance<=pair_distance**2,1))
        if not len(left):
            continue
        matched = np.zeros(len(landmarks),dtype=bool)
        for x,y,score in sorted(predictions[field],key=lambda row:-row[2]):
            if score<threshold:
                break
            d=((coordinates-(x,y))**2).sum(axis=1)
            eligible=np.flatnonzero((d<=radius**2)&~matched)
            if len(eligible):
                matched[eligible[d[eligible].argmin()]] = True
        pair_count += len(left)
        found += int((matched[left]&matched[right]).sum())
    return dict(pairs=pair_count,both=found,fraction=found/pair_count if pair_count else None)


def choose(truth, predictions):
    rows=[]
    for sep in (0,4,8,12,16,20):
        cleaned={field:suppress(points,sep) for field,points in predictions.items()}
        total,events=ranked_events(truth,cleaned,20)
        confidence=calibrate(total,events)
        m=neighbor_recovery(truth,cleaned,confidence)
        rows.append(dict(radius=sep,threshold=confidence,ap20=point_ap(total,events),neighbors=m))
    original=rows[0]["neighbors"]["fraction"]
    acceptable = [row for row in rows if original is None or row["neighbors"]["fraction"]>=original]
    return max(acceptable,key=lambda row:(row["ap20"],-row["radius"])),rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images",type=Path,default=Path("images"))
    parser.add_argument("--split",type=Path,default=Path("split.json"))
    parser.add_argument("--next-dir",type=Path,default=Path("next/yolo26s-pose/weights"))
    parser.add_argument("--prior",type=Path)
    parser.add_argument("--box-ablation",action="store_true")
    parser.add_argument("--out",type=Path,default=Path("screen.json"))
    args=parser.parse_args()
    torch.set_num_threads(4)
    torch.cuda.set_per_process_memory_fraction(.26)
    rows=json.loads(args.split.read_text(encoding="utf-8"))
    truth={split:split_truth(rows,split) for split in ("val","test")}
    paths={split:[args.images / name for name in group] for split,group in truth.items()}
    initial=json.loads(Path("metrics.json").read_text())["chosen"]
    refit=json.loads(Path("control-metrics.json").read_text())["chosen"]["detect"]["weight"]
    directory=args.next_dir
    candidates=sorted(directory.glob("epoch*.pt"))+[directory/"best.pt"]
    models={
        "detect_original":("detect",[Path(initial["detect"]["weight"])]),
        "detect_retreinado":("detect",[Path(refit)]),
        "pose11":("pose",[Path(initial["pose"]["weight"])]),
        "pose26":("pose",candidates),
        "mapa_de_centros":("heatmap",[Path("peak/best.pt")]),
    }

    def run(kind,weight,which,iou,nms):
        if kind!="heatmap":
            return yolo_points(weight,paths[which],kind,iou=iou,nms=nms)
        model=load_model(weight)
        return predict(model,loader(Images(paths[which],832),8))

    if args.prior:
        results=json.loads(args.prior.read_text(encoding="utf-8"))["reports"]
        pose11=Path(results["pose11"]["config"]["weight"])
        pose26=Path(results["pose26"]["config"]["weight"])
        queue=[
            ("pose11_iou85",("pose",[pose11]),.85,None),
            ("pose26_iou85",("pose",[pose26]),.85,None),
            ("pose26_um_para_um",("pose",[pose26]),.70,False),
        ]
    else:
        results={}
        queue=[(name,value,.70,None) for name,value in models.items()]
    if args.box_ablation:
        pose=results["pose11_iou85"]["config"]
        queue=[("pose11_iou85_centro_caixa",("detect",[Path(pose["weight"])]),.85,None)]
    for name,(kind,weights),iou,nms in queue:
        candidates=[]
        for weight in weights:
            validation=run(kind,weight,"val",iou,nms)
            config,sweep=choose(truth["val"],validation)
            candidates.append(dict(config,weight=str(weight),kind=kind,iou=iou,nms=nms,sweep=sweep))
        best=max(candidates,key=lambda item:item["ap20"])
        test=run(kind,Path(best["weight"]),"test",iou,nms)
        first=best["sweep"][0]
        pruned={field:suppress(points,best["radius"]) for field,points in test.items()}
        result=dict(
            config=best,
            test_raw=evaluate(truth["test"],test,first["threshold"]),
            test_filtered=evaluate(truth["test"],pruned,best["threshold"]),
            test_neighbors_raw=neighbor_recovery(truth["test"],test,first["threshold"]),
            test_neighbors_filtered=neighbor_recovery(truth["test"],pruned,best["threshold"]),
        )
        results[name]=result
        if name in ("pose11","pose26"):
            queue.append((name+"_centro_caixa",("detect",[Path(best["weight"])]),iou,nms))
        print(name,best["weight"],best["radius"],best["ap20"],result["test_filtered"]["20"],
              result["test_neighbors_filtered"],flush=True)
    eligible={key:value["config"] for key,value in results.items() if not key.endswith("_centro_caixa")}
    top_ap=max(eligible,key=lambda name:eligible[name]["ap20"])
    similar=[key for key,config in eligible.items() if config["ap20"] >= eligible[top_ap]["ap20"]-.01]
    winner=max(similar,key=lambda key:(eligible[key]["neighbors"]["both"],eligible[key]["ap20"]))
    args.out.write_text(json.dumps(dict(winner=winner,top_ap=top_ap,reports=results),indent=2),encoding="utf-8")
    print("selected",winner,flush=True)


if __name__=="__main__":
    main()
