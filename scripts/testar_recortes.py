"""Compara tamanhos de recorte em propostas fixas e na partição retida."""
import argparse
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms
from torchvision.models import convnext_tiny


MEAN = (.485, .456, .406)
STD = (.229, .224, .225)
SIZES = (96, 128, 160, 192, 224)


@lru_cache(maxsize=32)
def image_at(path):
    with Image.open(path) as image:
        return image.convert("RGB")


def crop(image, x, y, side):
    left, top = round(x) - side // 2, round(y) - side // 2
    right, bottom = left + side, top + side
    x0, y0 = max(0, left), max(0, top)
    patch = Image.new("RGB", (side, side), "white")
    clipped = (x0, y0, min(image.width, right), min(image.height, bottom))
    if clipped[2] > x0 and clipped[3] > y0:
        patch.paste(image.crop(clipped), (x0-left, y0-top))
    return patch


class Tiles(Dataset):
    def __init__(self, rows, data, mode, side):
        self.samples = [(data / r["file"], x, y, label)
                        for r in rows for x, y, label in r["cells"]]
        self.mode, self.side = mode, side
        self.augment = transforms.Compose([
            transforms.RandomHorizontalFlip(),
            transforms.RandomVerticalFlip(),
            transforms.RandomApply([transforms.RandomAffine(
                12, translate=(.045, .045), scale=(.91, 1.09), fill=255,
                interpolation=transforms.InterpolationMode.BILINEAR)], p=.8),
            transforms.ColorJitter(.15, .15, .12, .025),
        ])

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, i):
        file, x, y, label = self.samples[i]
        if self.mode == "train" and torch.rand(()) < .65:
            dx, dy = torch.randint(-23, 24, (2,)).tolist()
        elif self.mode == "offset":
            dx, dy = (i * 47 % 41) - 20, (i * 79 % 41) - 20
        else:
            dx = dy = 0
        tile = crop(image_at(file), x+dx, y+dy, self.side)
        if self.mode == "train":
            tile = self.augment(tile)
        return transforms.PILToTensor()(tile), label


def tensors(pixels, side=None):
    pixels = pixels.cuda(non_blocking=True).float().div_(255)
    if side is not None and side != pixels.shape[-1]:
        start = (pixels.shape[-1] - side) // 2
        pixels = pixels[:, :, start:start+side, start:start+side]
    if pixels.shape[-1] != 224:
        pixels = nn.functional.interpolate(pixels, size=(224, 224), mode="bilinear", align_corners=False)
    return transforms.functional.normalize(pixels, MEAN, STD).contiguous(memory_format=torch.channels_last)


def loader(rows, args, mode, side=224):
    return DataLoader(Tiles(rows, args.data, mode, side), batch_size=args.batch, shuffle=mode=="train",
                      num_workers=4, persistent_workers=True, pin_memory=True)


def model_from(path):
    pack = torch.load(path, map_location="cpu", weights_only=True)
    model = convnext_tiny(weights=None, num_classes=2)
    model.load_state_dict(pack["state"])
    return model.to("cuda", memory_format=torch.channels_last), pack["index"]


@torch.inference_mode()
def measure(model, index, batches, sides):
    labels = []
    all_scores = {side: [] for side in sides}
    model.eval()
    for pixels, y in batches:
        labels.extend(y.tolist())
        for side in sides:
            with torch.autocast("cuda", torch.bfloat16):
                raw = model(tensors(pixels, side))
            all_scores[side].extend(raw.float().softmax(1)[:, index].tolist())
    return {side: dict(ap=float(average_precision_score(labels,scores)),
                       auc=float(roc_auc_score(labels,scores)), n=len(labels))
            for side, scores in all_scores.items()}


def write_json(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, indent=2)+"\n")
    temp.replace(path)


def freeze(args, validation, held):
    model, index = model_from(args.weights)
    metrics = {
        "validation_shifted": measure(model,index,loader(validation,args,"offset"),SIZES),
        "test_centered": measure(model,index,loader(held,args,"center"),SIZES),
        "test_shifted": measure(model,index,loader(held,args,"offset"),SIZES),
    }
    write_json(args.out/"frozen.json", metrics)
    print("FROZEN", metrics, flush=True)
    score_riva(args, [(f"frozen-{side}", side, model, index) for side in SIZES], "external-frozen")
    del model


def train(args, training, validation, held):
    for side in args.sides:
        report = args.out / f"fit-{side}.json"
        if report.exists():
            continue
        torch.manual_seed(431)
        model,index = model_from(args.weights)
        fit = loader(training,args,"train",side)
        val = loader(validation,args,"offset",side)
        opt = torch.optim.AdamW(model.parameters(),lr=1.5e-5,weight_decay=.015)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt,args.epochs,eta_min=1e-6)
        history,best,top = [],-1,0
        checkpoint = args.out / f"fit-{side}.pt"
        for epoch in range(1,args.epochs+1):
            model.train()
            for x,y in fit:
                y = y.cuda(non_blocking=True)
                opt.zero_grad(set_to_none=True)
                with torch.autocast("cuda",torch.bfloat16):
                    loss = nn.functional.cross_entropy(model(tensors(x)),y if index==1 else 1-y,
                                                       label_smoothing=.025)
                loss.backward()
                opt.step()
            schedule.step()
            m = measure(model,index,val,(side,))[side]
            history.append(dict(epoch=epoch,**m))
            print("FIT",side,epoch,m,flush=True)
            if m["ap"] > best:
                top,best = epoch,m["ap"]
                torch.save(dict(index=index,state={k:v.detach().cpu().half() for k,v in model.state_dict().items()}),
                           checkpoint.with_suffix(".tmp"))
                checkpoint.with_suffix(".tmp").replace(checkpoint)
            if epoch >= 12 and epoch-top >= 7:
                break
        model.load_state_dict(torch.load(checkpoint,map_location="cpu",weights_only=True)["state"])
        write_json(report,dict(best_epoch=top,validation=best,history=history,
                               test_centered=measure(model,index,loader(held,args,"center",side),(side,))[side],
                               test_shifted=measure(model,index,loader(held,args,"offset",side),(side,))[side]))
        del val,fit,opt,schedule,model
    models = [(f"fit-{side}",side,*model_from(args.out/f"fit-{side}.pt")) for side in args.sides]
    score_riva(args, models, "external-fit")


@torch.inference_mode()
def score_riva(args, models, output):
    for _, _, model, _ in models:
        model.eval()
    input_rows = [json.loads(line) for line in args.proposals.read_text().splitlines()]
    field_names = json.loads(args.mapping.read_text())["query"] if args.mapping else None
    with (args.out/f"{output}.partial").open("w") as stream:
        for i,item in enumerate(input_rows,1):
            cells = item["original"]
            relative = (Path("riva") / (field_names[item["file"]] + ".png")
                        if field_names else Path(item["file"]))
            image = image_at(args.data / relative)
            scores = {name: [] for name, *_ in models}
            for start in range(0,len(cells),args.batch):
                batch = cells[start:start+args.batch]
                x = torch.from_numpy(np.stack([np.asarray(crop(image,c[0],c[1],224)) for c in batch])).permute(0,3,1,2)
                for name,side,model,index in models:
                    values = model(tensors(x,side)).softmax(1)[:,index].tolist()
                    scores[name].extend(values)
            row = dict(file=item["file"], maxima={name: max(values,default=0) for name,values in scores.items()})
            stream.write(json.dumps(row)+"\n")
            if i%100==0:
                stream.flush()
                print(output,i,flush=True)
    (args.out/f"{output}.partial").replace(args.out/f"{output}.jsonl")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--records", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--proposals", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, help="Mapeia o cache para as imagens públicas em data/riva")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sides", type=int, nargs="+", default=[160, 128, 224])
    parser.add_argument("--epochs", type=int, default=24)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--mode", choices=["frozen","fit","both","score"], default="both")
    args = parser.parse_args()
    torch.set_num_threads(4)
    torch.set_float32_matmul_precision("high")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.mode == "score":
        models = [(f"fit-{side}", side, *model_from(args.out / f"fit-{side}.pt")) for side in args.sides]
        score_riva(args, models, "external-fit")
        return
    if args.records is None or args.weights is None:
        parser.error("Use --records e --weights para avaliar os pesos iniciais ou treinar.")
    rows = json.loads(args.records.read_text())
    training,validation = train_test_split([r for r in rows if not r["held"]],test_size=.15,random_state=431)
    held = [r for r in rows if r["held"]]
    print("PARTITIONS",len(training),len(validation),len(held),flush=True)
    if args.mode in {"frozen","both"} and not (args.out/"external-frozen.jsonl").exists():
        freeze(args,validation,held)
    if args.mode in {"fit","both"}:
        train(args,training,validation,held)


if __name__ == "__main__":
    main()

