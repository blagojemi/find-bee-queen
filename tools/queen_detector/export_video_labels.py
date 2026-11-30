"""Turn the queen boxes from the Label Studio video project into training frames.

    .venv/bin/python export_video_labels.py [--project 6] [--step 5] [--out queen_data/vframes]

Rules (agreed with the labeller, see check_video_labels.py):
  * a region counts from its first to its last keyframe; between two keyframes the box is
    interpolated linearly. Keyframes more than HIDDEN_S apart mean "queen not visible" and
    the frames in between are dropped, except in SLOW videos (observation hive, the queen
    barely moves) where interpolation over long gaps was checked by eye and holds;
  * regions smaller than TINY % are accidental clicks; boxes are clipped to the frame;
  * every --step-th frame is used (30 fps clips: 5 -> 6 frames/s), every 3x step in SLOW videos;
  * blurry frames are dropped: sharpness around the box under BLUR x the region's median;
  * frames with drawn overlays (circles/squares/arrows of "spot the queen" answers) are dropped:
    more than OVERLAY % of the frame in saturated magenta/pink or blue. Paint dots on marked
    queens stay well below (measured <= 0.23 %, overlays >= 0.77 %). Red and green are not
    used (grass, red mulch, countdown digits); the few red circles are in MANUAL_DROP;
  * "answer" parts of spot-the-queen videos (ANSWER_CLIPS) are left out whole;
  * replays: a frame that looks like a kept frame of an earlier clip of the same video
    (dHash distance <= DUP_BITS) is dropped, so "now the answer" parts don't count twice;
  * negatives: clips the labeller confirmed have no queen (NEGATIVE_CLIPS), every NEG_STEP-th frame.
Output: <out>/images/*.jpg, <out>/labels/*.txt (YOLO, class 0 = queen), <out>/manifest.csv.
"""
import argparse
import csv
import shutil
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
import requests

from check_video_labels import HIDDEN_S, regions, real
from label_projects import URL, token

CLIPS = Path("queen_data/clips")
SLOW = {"bHdm5NrvMyg"}
NEGATIVE_CLIPS = {"XqsVEQueczk_0180-0201.mp4"}
NEG_STEP = 15
# "now the answer" parts of spot-the-queen videos: they replay the challenge with marks the
# colour test can't catch (yellow squares, white hands/arrows, captions); the first part has the same queen unmarked
ANSWER_CLIPS = {"Bgq093-lix8_0049-0092.mp4", "OQpT_5aczbY_0089-0156.mp4", "kEltICQnp74_0086-0194.mp4",
                "vSVkMQh3dUw_0120-0198.mp4"}
# frame ranges with a drawn mark the colour test misses (red/white circles), checked by eye
MANUAL_DROP = {"Q-iJWYEpeTU_0000-0011.mp4": [(310, 326)], "XqsVEQueczk_0237-0258.mp4": [(320, 350)],
               "Queen_honey_bee_laying_eggs.webm_0000-0063.mp4": [(50, 100)]}
BLUR = 0.4
OVERLAY = 0.4      # % of the frame
DUP_BITS = 12      # of 256
FPS = 30


def overlay_share(frame):
    small = cv2.resize(frame, (640, int(640 * frame.shape[0] / frame.shape[1])))
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(np.int16) for i in range(3))
    sat = (s > 150) & (v > 120)
    bands = [(h >= 135) & (h <= 172), (h >= 90) & (h <= 130)]
    return max((b & sat).mean() * 100 for b in bands)


def dhash(frame):
    g = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (17, 16), interpolation=cv2.INTER_AREA)
    return np.packbits(g[:, 1:] > g[:, :-1])


def sharpness(frame, box):
    H, W = frame.shape[:2]
    x, y, w, h = box
    cx, cy, side = (x + w / 2) * W, (y + h / 2) * H, max(w * W, h * H) * 2
    c = frame[int(max(0, cy - side / 2)):int(cy + side / 2), int(max(0, cx - side / 2)):int(cx + side / 2)]
    g = cv2.cvtColor(cv2.resize(c, (128, 128)), cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(g, cv2.CV_64F).var()


def boxes_by_frame(regs, video):
    """{frame: [(x, y, w, h) in 0..1]} from the regions' keyframes, one list per region."""
    per_region = []
    for r in regs:
        seq = sorted(r["value"]["sequence"], key=lambda k: k["frame"])
        out = {}
        for k in seq:
            if k["enabled"]:
                out[k["frame"]] = (k["x"], k["y"], k["width"], k["height"])
        for k0, k1 in zip(seq, seq[1:]):
            gap = k1["frame"] - k0["frame"]
            if not k0["enabled"] or (gap / FPS > HIDDEN_S and video not in SLOW):
                continue
            for f in range(k0["frame"] + 1, k1["frame"]):
                u = (f - k0["frame"]) / gap
                out[f] = tuple(k0[a] + (k1[a] - k0[a]) * u for a in ("x", "y", "width", "height"))
        per_region.append({f: clip_box(b) for f, b in out.items()})
    return per_region


def clip_box(b):
    x, y, w, h = (v / 100 for v in b)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(1, x + w), min(1, y + h)
    return (x0, y0, max(0, x1 - x0), max(0, y1 - y0))


def iou(a, b):
    ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / (a[2] * a[3] + b[2] * b[3] - i + 1e-9)


def process(job):
    clip, video, regs, negative, step, out = job
    stem = Path(clip).stem
    if negative:
        wanted = None
    else:
        per_region = boxes_by_frame(regs, video)
        wanted = defaultdict(list)
        for reg in per_region:
            for f, b in reg.items():
                if b[2] > 0.002 and b[3] > 0.002 and all(iou(b, o) < 0.3 for o in wanted[f]):
                    wanted[f].append(b)
    first = min(wanted) if wanted else 0
    if video in SLOW:
        step *= 3
    cap = cv2.VideoCapture(str(CLIPS / clip))
    rows, f = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        f += 1
        if negative:
            if f % NEG_STEP:
                continue
            boxes = []
        else:
            if f not in wanted or (f - first) % step:
                continue
            boxes = wanted[f]
        ov = overlay_share(frame)
        name = f"{stem}_f{f:05d}"
        sharp = np.mean([sharpness(frame, b) for b in boxes]) if boxes else 0.0
        manual = any(a <= f <= b for a, b in MANUAL_DROP.get(clip, []))
        drop = "overlay" if ov > OVERLAY or manual else ""
        if not drop:
            cv2.imwrite(str(out / "images" / f"{name}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        rows.append({"file": f"{name}.jpg", "video": video, "clip": clip, "frame": f,
                     "kind": "neg" if negative else "pos", "boxes": boxes, "sharp": round(sharp, 1),
                     "overlay": round(ov, 3), "hash": dhash(frame).tobytes().hex(), "drop": drop})
    # blur: relative to this clip's own sharpness (videos differ a lot in detail and compression)
    pos = [r for r in rows if r["kind"] == "pos" and not r["drop"]]
    if pos:
        med = float(np.median([r["sharp"] for r in pos]))
        for r in pos:
            if r["sharp"] < BLUR * med:
                r["drop"] = "blur"
                (out / "images" / r["file"]).unlink()
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", type=int, default=6)
    ap.add_argument("--step", type=int, default=5)
    ap.add_argument("--out", default="queen_data/vframes")
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    for d in ("images", "labels"):
        (out / d).mkdir(parents=True)

    seg = {r["clip"]: r for r in csv.DictReader(open(CLIPS / "segments.csv"))}
    r = requests.get(f"{URL}/api/projects/{args.project}/export", params={"exportType": "JSON"},
                     headers={"Authorization": f"Token {token()}"}, timeout=120)
    r.raise_for_status()
    jobs = []
    for t in r.json():
        if not t["annotations"]:
            continue
        a = t["annotations"][-1]
        clip = t["data"]["clip"]
        video = seg[clip]["video"]
        if a.get("was_cancelled") or clip in ANSWER_CLIPS:
            continue
        regs = [g for g in regions(a) if real(g)]
        if regs:
            jobs.append((clip, video, regs, False, args.step, out))
        elif clip in NEGATIVE_CLIPS:
            jobs.append((clip, video, [], True, args.step, out))
    with Pool(16) as pool:
        rows = [row for rs in pool.map(process, jobs) for row in rs]

    # replays: compare each video's clips in time order, keep the first look of a scene
    by_video = defaultdict(list)
    for row in rows:
        by_video[row["video"]].append(row)
    for vrows in by_video.values():
        kept = {}
        for row in sorted(vrows, key=lambda r: (int(seg[r["clip"]]["start_s"]), r["frame"])):
            if row["drop"]:
                continue
            h = np.unpackbits(np.frombuffer(bytes.fromhex(row["hash"]), np.uint8))
            earlier = [k for c, ks in kept.items() if c != row["clip"] for k in ks]
            if earlier and min(int((h != k).sum()) for k in earlier) <= DUP_BITS:
                row["drop"] = "replay"
                (out / "images" / row["file"]).unlink()
                continue
            kept.setdefault(row["clip"], []).append(h)

    for row in rows:
        if not row["drop"]:
            (out / "labels" / (Path(row["file"]).stem + ".txt")).write_text("".join(
                f"0 {x + w / 2:.6f} {y + h / 2:.6f} {w:.6f} {h:.6f}\n" for x, y, w, h in row["boxes"]))
    with (out / "manifest.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "video", "clip", "frame", "kind", "n_boxes", "sharp",
                                           "overlay", "drop"])
        w.writeheader()
        for row in rows:
            w.writerow({k: row[k] for k in w.fieldnames if k in row} | {"n_boxes": len(row["boxes"])})

    kept = [r for r in rows if not r["drop"]]
    drops = defaultdict(int)
    for r in rows:
        drops[r["drop"] or "kept"] += 1
    print(f"{len(jobs)} clips -> {len(kept)} frames kept "
          f"({sum(r['kind'] == 'pos' for r in kept)} with queen, {sum(r['kind'] == 'neg' for r in kept)} negative) "
          f"from {len({r['video'] for r in kept})} videos; " + ", ".join(f"{k} {v}" for k, v in sorted(drops.items())))
    per_video = defaultdict(int)
    for r in kept:
        per_video[r["video"]] += 1
    for v, n in sorted(per_video.items(), key=lambda x: -x[1]):
        print(f"  {v:28s} {n}")


if __name__ == "__main__":
    main()
