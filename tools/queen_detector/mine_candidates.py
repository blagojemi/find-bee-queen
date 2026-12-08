"""Run the queen detector over the labelled video frames and sort its boxes into true / false.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 .venv/bin/python mine_candidates.py \
        [--model runs/v2_960/weights/best.pt] [--imgsz 960] [--conf 0.2]

Every frame in queen_data/vframes has the queen boxed (one queen per hive), so a detector box
that doesn't overlap the labelled queen is certainly not a queen: mostly drones and big workers,
the look-alikes the detector confuses (phone test 2026-11-30, dark Carnica comb). These boxes
plus the labelled queens are the training data for a second-stage crop classifier.

Writes queen_data/candidates/candidates.csv: one row per labelled queen and per detector box:
  file, video, kind (queen = labelled queen, hit = detector box on her, false = box elsewhere),
  conf, x1, y1, x2, y2 (pixels), iou (with the labelled queen)
"""
import argparse
import csv
from pathlib import Path

from PIL import Image
from ultralytics import YOLO, settings

settings.update({"sync": False})
VF = Path("queen_data/vframes")
OUT = Path("queen_data/candidates")


def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="runs/v2_960/weights/best.pt")
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--conf", type=float, default=0.2)
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()

    rows = [r for r in csv.DictReader(open(VF / "manifest.csv")) if not r["drop"] and r["kind"] == "pos"]
    model = YOLO(args.model)
    OUT.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(0, len(rows), args.batch):
        chunk = rows[i:i + args.batch]
        paths = [str(VF / "images" / r["file"]) for r in chunk]
        for r, res in zip(chunk, model.predict(paths, imgsz=args.imgsz, conf=args.conf, classes=[0],
                                               verbose=False, device=0)):
            w, h = Image.open(VF / "images" / r["file"]).size
            gts = []
            for line in (VF / "labels" / (Path(r["file"]).stem + ".txt")).read_text().split("\n"):
                if line.strip():
                    _, cx, cy, bw, bh = map(float, line.split()[:5])
                    gts.append(((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h))
            for g in gts:
                out.append([r["file"], r["video"], "queen", "", *[round(v, 1) for v in g], 1.0])
            for box, c in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist()):
                best = max((iou(box, g) for g in gts), default=0.0)
                kind = "hit" if best >= 0.3 else "false"
                out.append([r["file"], r["video"], kind, round(c, 3), *[round(v, 1) for v in box], round(best, 3)])
        print(f"\r{min(i + args.batch, len(rows))}/{len(rows)} frames", end="", flush=True)
    print()
    with open(OUT / "candidates.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["file", "video", "kind", "conf", "x1", "y1", "x2", "y2", "iou"])
        wr.writerows(out)
    kinds = {}
    for o in out:
        kinds[o[2]] = kinds.get(o[2], 0) + 1
    print(kinds, "->", OUT / "candidates.csv")


if __name__ == "__main__":
    main()
