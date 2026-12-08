"""Compara o centro das caixas YOLO11s aos pontos de YOLO11s-Pose."""
import argparse
import json
from pathlib import Path

import torch
from ultralytics import YOLO

if __package__:
    from .point_metrics import calibrate, evaluate, point_ap, ranked_events, split_truth
else:
    from point_metrics import calibrate, evaluate, point_ap, ranked_events, split_truth


def yolo_points(weights, paths, kind, minimum=.003, iou=.70, nms=None):
    inference = YOLO(weights)
    output = {}
    postprocess = {} if nms is None else {"nms":nms}
    for start in range(0,len(paths),8):
        batch = paths[start:start+8]
        results = inference.predict(
            [str(path) for path in batch], imgsz=832, batch=8, device=0,
            conf=minimum, iou=iou, max_det=300, verbose=False, stream=True, **postprocess,
        )
        for path,item in zip(batch,results,strict=True):
            scores = item.boxes.conf.cpu().numpy()
            if kind == "pose":
                xy = item.keypoints.xy[:,0].cpu().numpy()
            else:
                xy = item.boxes.xywh[:,:2].cpu().numpy()
            output[path.name] = [[float(x),float(y),float(s)] for (x,y),s in zip(xy,scores,strict=True)]
    return output


def compare(rows, images, methods):
    val = split_truth(rows,"val")
    test = split_truth(rows,"test")
    val_paths = [images / name for name in val]
    test_paths = [images / name for name in test]
    chosen = {}
    reports = {}
    for kind, weights in methods.items():
        candidates = []
        for weight in weights:
            predictions = yolo_points(weight,val_paths,kind)
            total, events = ranked_events(val,predictions,20)
            candidates.append((point_ap(total,events),weight,calibrate(total,events)))
        best_ap, best_weight, threshold = max(candidates,key=lambda row: row[0])
        print(kind,"validation",[(weight.name,round(ap,4)) for ap,weight,_ in candidates],flush=True)
        preds = yolo_points(best_weight,test_paths,kind)
        chosen[kind] = dict(weight=str(best_weight), threshold=threshold)
        reports[kind] = {
            "validation_ap20":best_ap,"checkpoint":str(best_weight),
            "calibrated":evaluate(test,preds,threshold),"fixed_035":evaluate(test,preds,.35),
        }
    return chosen,reports


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images",type=Path,default=Path("images"))
    parser.add_argument("--split",type=Path,default=Path("split.json"))
    parser.add_argument("--baseline",type=Path,default=Path("baseline.pt"))
    parser.add_argument("--pose-dir",type=Path,default=Path("run/model/weights"))
    parser.add_argument("--detect-control-dir",type=Path)
    parser.add_argument("--out",type=Path,default=Path("metrics.json"))
    args=parser.parse_args()
    torch.set_num_threads(4)
    torch.cuda.set_per_process_memory_fraction(.22)
    rows=json.loads(args.split.read_text(encoding="utf-8"))
    if args.detect_control_dir:
        directory=args.detect_control_dir
        methods={"detect":sorted(directory.glob("epoch*.pt"))+[directory/"best.pt"]}
    else:
        directory=args.pose_dir
        methods={"detect":[args.baseline], "pose":sorted(directory.glob("epoch*.pt"))+[directory/"best.pt"]}
    chosen,reports=compare(rows,args.images,methods)
    output=dict(chosen=chosen,reports=reports)
    args.out.write_text(json.dumps(output,indent=2),encoding="utf-8")
    print(json.dumps(output,indent=2),flush=True)


if __name__ == "__main__":
    main()
