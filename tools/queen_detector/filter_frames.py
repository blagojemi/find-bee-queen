"""Drop video frames that are not worth labelling.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 .venv/bin/python filter_frames.py

Reads queen_data/video_frames/frames.csv, writes frames_clean.csv (kept) and
rejected.csv + rejected.html (with the reason, to check by eye). A frame is
dropped when:
  low_res  its short side is under MIN_SIDE px
  blurry   sharpness (Laplacian variance at 640 px wide) under MIN_SHARPNESS
  too_far  bees too small to spot the queen (whole frame filmed from a distance):
           estimated bee size under MIN_BEE_SIZE px at 1080p. Kept in rejected.csv,
           these are the app's view and can be pre-labelled by a later model.
  no_bees  CLIP (zero-shot) finds it far more like a face, title, bee suit, hive box,
           grass, hand, empty comb ... than like bees on comb (bee share < MIN_BEE_SHARE).
           Confirmed queen ranges (kind queen) use the much lower MIN_BEE_SHARE_QUEEN.
The old bee check and v1 detector are still recorded (bee_score, bees_v1) but
don't decide: both miss bees on whole frames filmed from a distance.
"""
import csv
import html
import subprocess
from pathlib import Path

from ultralytics import YOLO, settings

settings.update({"sync": False})

MIN_SIDE = 720
MIN_SHARPNESS = 150
MIN_BEE_SIZE = 30  # strongest blob scale (LoG), in px at 1080p; ~half a bee's length
MIN_BEES = 3
NO_BEES_BELOW = 0.35
MIN_BEE_SHARE = 0.6
MIN_BEE_SHARE_QUEEN = 0.1  # confirmed queen ranges: drop only title cards etc.
BEE_PROMPTS = [
    "a photo of a beehive frame covered with honey bees",
    "a close-up photo of honey bees on honeycomb",
    "many honey bees crawling on wax comb",
    "a wooden frame densely covered with honey bees filling the picture",
]
OTHER_PROMPTS = [
    "a photo of a person's face", "a beekeeper wearing a white bee suit",
    "a title screen with text", "a black screen", "the outside of a wooden beehive box",
    "grass, trees and sky", "a hand holding a single bee", "an empty honeycomb without bees",
    "a bee smoker and beekeeping tools", "a person talking to the camera",
    "a video title card with large colorful text", "the tops of wooden frames in an open hive box",
]
FRAMES = Path("queen_data/video_frames")
BEE_CHECK = Path("../bee_check").resolve()
BEE_MODEL = Path("../../app/src/main/assets/bee_check.tflite").resolve()

# Runs in the bee_check venv (TensorFlow), 16 processes.
BEE_SCORE_CODE = """
import sys, csv, cv2
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1])
from eval_video import BeeModel
from pathlib import Path
model = None
def score(path):
    global model
    if model is None:
        model = BeeModel(Path(sys.argv[2]))
    rgb = cv2.cvtColor(cv2.imread(path), cv2.COLOR_BGR2RGB)
    return path, model.bee_score(rgb)
paths = [l.strip() for l in open(sys.argv[3])]
with Pool(16) as pool:
    res = pool.map(score, paths, chunksize=20)
w = csv.writer(open(sys.argv[4], "w", newline=""))
w.writerows(res)
"""


def bee_scores(paths):
    lst, out = FRAMES / "_paths.txt", FRAMES / "_bee_scores.csv"
    lst.write_text("\n".join(str(p) for p in paths))
    subprocess.run([str(BEE_CHECK / ".venv/bin/python"), "-c", BEE_SCORE_CODE,
                    str(BEE_CHECK), str(BEE_MODEL), str(lst), str(out)], check=True)
    scores = {p: float(s) for p, s in csv.reader(open(out))}
    lst.unlink()
    out.unlink()
    return scores


def bee_counts(paths):
    model = YOLO("runs/v1_416/best.pt")
    counts = {}
    for i in range(0, len(paths), 64):
        batch = [str(p) for p in paths[i:i + 64]]
        for p, r in zip(batch, model.predict(batch, imgsz=640, conf=0.25, device=0, verbose=False)):
            counts[p] = len(r.boxes)
    return counts


def _bee_size(path):
    import cv2
    import numpy as np
    g = cv2.imread(path, cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255
    h, w = g.shape
    g = cv2.resize(g, (int(w * 1080 / h), 1080), interpolation=cv2.INTER_AREA)
    g = g[135:945, int(g.shape[1] * .15):int(g.shape[1] * .85)]  # centre
    sigmas = [2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32]
    resp = [np.abs(s * s * cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), s), cv2.CV_32F)).mean()
            for s in sigmas]
    return sigmas[int(np.argmax(resp))] * 2.83


def bee_sizes(paths):
    import cv2
    from multiprocessing import Pool
    cv2.setNumThreads(1)
    with Pool(24) as pool:
        return dict(zip(paths, pool.map(_bee_size, paths, chunksize=10)))


def clip_bee_share(paths):
    import open_clip
    import torch
    from PIL import Image
    model, _, preprocess = open_clip.create_model_and_transforms("ViT-L-14", pretrained="laion2b_s32b_b82k")
    tok = open_clip.get_tokenizer("ViT-L-14")
    model = model.cuda().eval()
    with torch.no_grad(), torch.autocast("cuda"):
        text = model.encode_text(tok(BEE_PROMPTS + OTHER_PROMPTS).cuda())
        text = text / text.norm(dim=-1, keepdim=True)
        share = {}
        for i in range(0, len(paths), 64):
            batch = paths[i:i + 64]
            imgs = torch.stack([preprocess(Image.open(p).convert("RGB")) for p in batch]).cuda()
            f = model.encode_image(imgs)
            f = f / f.norm(dim=-1, keepdim=True)
            probs = (100 * f @ text.T).softmax(dim=-1)[:, :len(BEE_PROMPTS)].sum(dim=-1)
            share.update(zip(batch, probs.float().tolist()))
    return share


def main():
    rows = list(csv.DictReader(open(FRAMES / "frames.csv")))
    paths = [str((FRAMES / r["file"]).resolve()) for r in rows]
    print("bee check ...", flush=True)
    scores = bee_scores(paths)
    print("v1 detector ...", flush=True)
    counts = bee_counts(paths)
    print("CLIP ...", flush=True)
    clip = clip_bee_share(paths)
    print("bee size ...", flush=True)
    size = bee_sizes(paths)

    kept, rejected = [], []
    for r, p in zip(rows, paths):
        r["bee_score"] = f"{scores[p]:.2f}"
        r["bees_v1"] = counts[p]
        r["clip_bees"] = f"{clip[p]:.2f}"
        r["bee_size"] = f"{size[p]:.0f}"
        if min(int(r["width"]), int(r["height"])) < MIN_SIDE:
            r["reason"] = "low_res"
        elif float(r["sharpness"]) < MIN_SHARPNESS:
            r["reason"] = "blurry"
        elif clip[p] < (MIN_BEE_SHARE_QUEEN if r["kind"] == "queen" else MIN_BEE_SHARE):
            r["reason"] = "no_bees"
        elif size[p] < MIN_BEE_SIZE:
            r["reason"] = "too_far"
        else:
            r["reason"] = ""
        (rejected if r["reason"] else kept).append(r)

    for name, data in (("frames_clean.csv", kept), ("rejected.csv", rejected)):
        with (FRAMES / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(data)
    cards = "".join(
        f'<figure><img src="{html.escape(r["file"])}" loading="lazy"><figcaption>{r["reason"]} · '
        f'sharp {r["sharpness"]} · clip {r["clip_bees"]} · {r["file"]}</figcaption></figure>'
        for r in rejected if r["reason"] != "low_res")
    (FRAMES / "rejected.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Rejected frames</title><style>body{font:13px system-ui;'
        'background:#111;color:#ddd;margin:16px}.g{display:grid;grid-template-columns:repeat(auto-fill,'
        'minmax(260px,1fr));gap:8px}figure{margin:0}img{width:100%}figcaption{font:11px monospace;color:#999}'
        f'</style><h1>{len(rejected)} rejected (low_res not shown)</h1><div class="g">{cards}</div>')

    by = {}
    for r in rejected:
        by[r["reason"]] = by.get(r["reason"], 0) + 1
    print(f"kept {len(kept)} of {len(rows)}; rejected {by}")
    for kind in ("queen", "queen_near", "negative", "other"):
        n_all = sum(r["kind"] == kind for r in rows)
        n_kept = sum(r["kind"] == kind for r in kept)
        print(f"  {kind:10s} {n_kept:5d} of {n_all}")


if __name__ == "__main__":
    main()
