"""Pull labelling frames out of the downloaded inspection videos.

    .venv/bin/python extract_frames.py            # all videos in queen_data/videos

Sampling per video, from the "Queen visible" column of queen_bee_videos.csv:
  queen      confirmed ranges (start–end)          3 frames/s
  queen_near start-only sightings, next 15 s       3 frames/s
  negative   rows marked HARD NEGATIVE             0.5 frames/s
  other      the rest of every video               1 frame/s
In-hand marking scenes are skipped (EXCLUDE). Blurry frames (sharpness below
half the video's median) and near-repeats of the last kept frame (phash) are
dropped. Frames go to <out>/video_frames/<id>/<id>_t<ms>.jpg; frames.csv lists
them with their kind, so labelling can start with the queen ranges.
"""
import argparse
import csv
import json
import re
from multiprocessing import Pool
from pathlib import Path

import cv2
import imagehash
from PIL import Image

RATE = {"queen": 3.0, "queen_near": 3.0, "negative": 0.5, "other": 1.0}
NEAR_S = 15
REPEAT_DISTANCE = {"queen": 4, "queen_near": 4, "negative": 10, "other": 8}
# Seconds to skip: queen caught or held in the hand (from the Notes column).
EXCLUDE = {
    "tqQ1e5CKEls": [(101, 123)],
    "ucICJ4CSpJE": [(180, 307)],
    "ou2jWbMpwYA": [(644, 746)],
}


def seconds(t: str) -> float:
    parts = [float(p) for p in t.split(":")]
    return parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0] * 3600 + parts[1] * 60 + parts[2]


def parse_ranges(text: str):
    """'0:09–0:24, 1:01–1:13' -> ranges; '1:11 (start only…)' -> start-only times."""
    ranges, starts = [], []
    for a, b in re.findall(r"(\d+:\d{2})\s*[–-]\s*(\d+:\d{2})", text):
        ranges.append((seconds(a), seconds(b)))
    rest = re.sub(r"\d+:\d{2}\s*[–-]\s*\d+:\d{2}", "", text)
    if "unverified" not in text.split("(")[0]:
        starts = [seconds(t) for t in re.findall(r"(\d+:\d{2})", rest.split(";")[0])]
    return ranges, starts


def kind_at(t, ranges, starts, negative):
    if any(a <= t <= b for a, b in ranges):
        return "queen"
    if any(s <= t <= s + NEAR_S for s in starts):
        return "queen_near"
    return "negative" if negative else "other"


def sharpness(gray):
    return cv2.Laplacian(gray, cv2.CV_64F).var()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="queen_data")
    ap.add_argument("--jobs", type=int, default=16, help="videos processed in parallel")
    args = ap.parse_args()
    root = Path(args.out)
    out = root / "video_frames"
    metas = sorted((root / "videos").glob("*.json"))
    cv2.setNumThreads(1)
    with Pool(args.jobs) as pool:
        per_video = pool.starmap(process_video, [(m, root, out) for m in metas])
    rows = [r for rs in per_video for r in rs]

    with (out / "frames.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    total = {k: sum(1 for r in rows if r["kind"] == k) for k in RATE}
    print(f"\n{len(rows)} frames in {out}: {total}")


def process_video(meta_path: Path, root: Path, out: Path):
    rows = []
    if True:  # one video
        meta = json.loads(meta_path.read_text())
        vid = meta["id"]
        visible = meta.get("Queen visible (time ranges)", "")
        negative = "HARD NEGATIVE" in visible
        ranges, starts = ([], []) if negative else parse_ranges(visible)
        excl = EXCLUDE.get(vid, [])

        cap = cv2.VideoCapture(str(root / "videos" / f"{vid}.mp4"))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        candidates, idx, next_t = [], 0, 0.0
        while cap.grab():
            t = idx / fps
            idx += 1
            k = kind_at(t, ranges, starts, negative)
            if t + 1e-6 < next_t or any(a <= t <= b for a, b in excl):
                continue
            next_t = t + 1.0 / RATE[k]
            ok, frame = cap.retrieve()
            if not ok:
                break
            small = cv2.resize(frame, (640, int(640 * frame.shape[0] / frame.shape[1])))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            # Keep the frame JPEG-encoded: full frames of a long video don't fit in RAM.
            jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
            candidates.append((t, k, jpg, frame.shape[1], frame.shape[0],
                               sharpness(gray), imagehash.phash(Image.fromarray(gray))))
        cap.release()
        if not candidates:
            print(f"{vid}: no frames read", flush=True)
            return rows

        sharp = sorted(c[5] for c in candidates)
        cut = sharp[len(sharp) // 2] * 0.5
        vdir = out / vid
        vdir.mkdir(parents=True, exist_ok=True)
        kept, last = 0, None
        for t, k, jpg, width, height, s, h in candidates:
            if s < cut and k not in ("queen", "queen_near"):
                continue
            if last is not None and h - last <= REPEAT_DISTANCE[k]:
                continue
            last = h
            name = f"{vid}_t{int(t * 1000):07d}.jpg"
            (vdir / name).write_bytes(jpg)
            rows.append({"file": f"{vid}/{name}", "video": vid, "t_s": f"{t:.2f}", "kind": k,
                         "sharpness": f"{s:.0f}", "width": width, "height": height,
                         "licence": meta.get("Licence", ""), "url": meta.get("Link", "")})
            kept += 1
        counts = {k: sum(1 for r in rows if r["video"] == vid and r["kind"] == k) for k in RATE}
        print(f"{vid}: {len(candidates)} sampled, {kept} kept  {counts}", flush=True)
    return rows


if __name__ == "__main__":
    main()
