"""Label Studio project with the detector's queen boxes pre-drawn, for a quick yes/no check.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 .venv/bin/python prelabel_project.py \
        --model runs/v1_416/best.pt --title "Queen: check" --imgsz 1280

Takes the far-view frames (rejected.csv reason too_far) from queen time ranges first,
then the rest. Each task carries the model's boxes as a prediction: the labeller
deletes wrong boxes, fixes or adds missing ones, and submits.
"""
import argparse
import csv
from pathlib import Path

import requests
from ultralytics import YOLO, settings

from label_projects import CONFIG, URL, token

settings.update({"sync": False})
FRAMES = Path("queen_data/video_frames").resolve()
INSTRUCTIONS = (
    "<p>The pink boxes are the model's guesses. <b>Zoom in</b> (mouse wheel) on each.</p>"
    "<p>Wrong box (a worker): select it and press Delete. Queen without a box: <b>q</b> + drag. "
    "Then Submit (also when no queen is left).<br>Can't tell: Skip.</p>"
)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="runs/v1_416/best.pt")
    ap.add_argument("--title", default="Queen: check")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.25)
    args = ap.parse_args()

    rows = [r for r in csv.DictReader(open(FRAMES / "rejected.csv")) if r["reason"] == "too_far"]
    rows.sort(key=lambda r: (r["kind"] not in ("queen", "queen_near"), r["video"], float(r["t_s"])))
    model = YOLO(args.model)
    tasks = []
    for i in range(0, len(rows), 16):
        batch = rows[i:i + 16]
        for r, res in zip(batch, model.predict([str(FRAMES / r["file"]) for r in batch], imgsz=args.imgsz,
                                                conf=args.conf, classes=[0], device=0, verbose=False)):
            h, w = res.orig_shape
            result = [{
                "from_name": "label", "to_name": "image", "type": "rectanglelabels",
                "original_width": w, "original_height": h, "score": float(c),
                "value": {"x": x1 / w * 100, "y": y1 / h * 100, "width": (x2 - x1) / w * 100,
                          "height": (y2 - y1) / h * 100, "rotation": 0, "rectanglelabels": ["queen"]},
            } for (x1, y1, x2, y2), c in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist())]
            tasks.append({
                "data": {"image": f"/data/local-files/?d=video_frames/{r['file']}",
                         "info": f"{r['video']}  t={float(r['t_s']):.1f}s  ({r['kind']})  {len(result)} guesses",
                         "video": r["video"], "t_s": r["t_s"], "kind": r["kind"]},
                "predictions": [{"model_version": Path(args.model).parent.name, "result": result,
                                 "score": max([x["score"] for x in result], default=0)}],
            })

    s = requests.Session()
    s.headers["Authorization"] = f"Token {token()}"
    p = s.post(f"{URL}/api/projects", json={
        "title": args.title, "label_config": CONFIG, "expert_instruction": INSTRUCTIONS,
        "show_instruction": True, "show_skip_button": True, "maximum_annotations": 1,
        "sampling": "Sequential sampling", "show_collab_predictions": True,
    })
    p.raise_for_status()
    pid = p.json()["id"]
    s.post(f"{URL}/api/storages/localfiles", json={
        "project": pid, "path": str(FRAMES), "use_blob_urls": False,
        "title": "video frames", "regex_filter": r".*\.jpg"}).raise_for_status()
    s.post(f"{URL}/api/projects/{pid}/import", json=tasks).raise_for_status()
    n_box = sum(bool(t["predictions"][0]["result"]) for t in tasks)
    print(f"{args.title}: project {pid}, {len(tasks)} tasks, {n_box} with a guessed queen")


if __name__ == "__main__":
    main()
