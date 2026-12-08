"""Second stage: a queen / not_queen classifier on full-resolution crops of detector candidates.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 .venv/bin/python train_crop_classifier.py \
        [--val ucICJ4CSpJE,OQpT_5aczbY,q0TTh80xm5k,FfKtZnev2i4,tqQ1e5CKEls] [--imgsz 128] [--name crop_v1]

Input: queen_data/candidates/candidates.csv (mine_candidates.py). queen = the labelled queen boxes,
not_queen = detector boxes away from her (drones, big workers). The detector at 960 px can't see the
queen's pointed abdomen tip; a crop from the full frame can.
Builds queen_data/crops/{train,val}/{queen,not_queen}/ split by video (val videos never trained on),
trains a YOLOv8n-cls, then prints how many queens it keeps and how many look-alikes it drops on val.
"""
import argparse
import csv
import random
import shutil
from collections import defaultdict
from pathlib import Path

from PIL import Image
from ultralytics import YOLO, settings

settings.update({"sync": False})
VF = Path("queen_data/vframes/images")
OUT = Path("queen_data/crops")
CONTEXT = 1.5  # crop side = CONTEXT x the box's longer side
MAX_QUEENS = 80  # per video: frames of one video are near duplicates
NEG_REPEAT = 3  # jittered copies of each training look-alike, there are few


def crop(img, box, size, jitter=0.0):
    x1, y1, x2, y2 = box
    side = CONTEXT * max(x2 - x1, y2 - y1) * (1 + random.uniform(-jitter, jitter))
    cx = (x1 + x2) / 2 + random.uniform(-jitter, jitter) * side
    cy = (y1 + y2) / 2 + random.uniform(-jitter, jitter) * side
    return img.crop((round(cx - side / 2), round(cy - side / 2), round(cx + side / 2), round(cy + side / 2))).resize(
        (size, size), Image.BILINEAR)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--val", default="ucICJ4CSpJE,OQpT_5aczbY,q0TTh80xm5k,FfKtZnev2i4,tqQ1e5CKEls")
    ap.add_argument("--imgsz", type=int, default=128)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--name", default="crop_v1")
    args = ap.parse_args()
    val_videos = set(args.val.split(","))
    random.seed(0)

    rows = list(csv.DictReader(open("queen_data/candidates/candidates.csv")))
    queens = defaultdict(list)
    for r in rows:
        if r["kind"] == "queen":
            queens[r["video"]].append(r)
    picked = []
    for v, rs in queens.items():
        step = max(1, len(rs) // MAX_QUEENS)
        picked += [("queen", r) for r in rs[::step][:MAX_QUEENS]]
    picked += [("not_queen", r) for r in rows if r["kind"] == "false"]

    if OUT.exists():
        shutil.rmtree(OUT)
    for split in ("train", "val"):
        for cls in ("queen", "not_queen"):
            (OUT / split / cls).mkdir(parents=True)
    meta = []  # val crops: name, class, detector conf
    count = defaultdict(int)
    by_file = defaultdict(list)
    for cls, r in picked:
        by_file[r["file"]].append((cls, r))
    for i, (file, items) in enumerate(sorted(by_file.items())):
        img = Image.open(VF / file).convert("RGB")
        for j, (cls, r) in enumerate(items):
            split = "val" if r["video"] in val_videos else "train"
            box = [float(r[k]) for k in ("x1", "y1", "x2", "y2")]
            copies = NEG_REPEAT if split == "train" and cls == "not_queen" else 1
            for c in range(copies):
                name = f"{Path(file).stem}_{j}_{c}.jpg"
                crop(img, box, args.imgsz, jitter=0.1 if c else 0.0).save(OUT / split / cls / name, quality=95)
                count[split, cls] += 1
            if split == "val":
                meta.append((name, cls, r["conf"]))
        print(f"\r{i + 1}/{len(by_file)} frames", end="", flush=True)
    print("\ncrops:", dict(count))

    model = YOLO("yolov8n-cls.pt")
    model.train(data=str(OUT.resolve()), imgsz=args.imgsz, epochs=args.epochs, batch=128, patience=15,
                fliplr=0.5, flipud=0.5, device=0, project=str(Path("runs").resolve()), name=args.name, exist_ok=True, plots=False)

    best = YOLO(f"runs/{args.name}/weights/best.pt")
    qi = {v: k for k, v in best.names.items()}["queen"]
    probs = {}
    files = [OUT / "val" / cls / name for name, cls, _ in meta]
    for k in range(0, len(files), 256):
        for f, res in zip(files[k:k + 256], best.predict([str(f) for f in files[k:k + 256]], imgsz=args.imgsz,
                                                         verbose=False, device=0)):
            probs[f.name] = float(res.probs.data[qi])
    print("\nval, by threshold on p(queen):")
    print("thr   queens kept   look-alikes dropped (all / det conf>=0.25)")
    for thr in (0.3, 0.5, 0.7, 0.9):
        q = [probs[n] >= thr for n, c, _ in meta if c == "queen"]
        neg = [(probs[n] < thr, float(conf)) for n, c, conf in meta if c == "not_queen"]
        hard = [d for d, conf in neg if conf >= 0.25]
        print(f"{thr:.1f}   {sum(q)}/{len(q)} ({sum(q) / len(q):.0%})   "
              f"{sum(d for d, _ in neg)}/{len(neg)} / {sum(hard)}/{len(hard)}")


if __name__ == "__main__":
    main()
