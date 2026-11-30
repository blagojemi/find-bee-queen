"""Still-frame labelling project from the video clips: one box per frame where the queen is seen.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 .venv/bin/python frames_project.py \
        [--video-project 6] [--rate 1] [--title "Queen: frames"]

Takes the clips of the video project that are still unlabelled, samples RATE frames/s
(time from the clip, so start + t matches YouTube), drops blurry frames, far views
(bees too small, filter_frames.MIN_BEE_SIZE), near-repeats and frames CLIP doesn't see as
bees on comb, keeps at most PER_VIDEO per video, then creates an image project. Frames where the v1 detector (1280 px) sees a likely queen come first.
Frames: queen_data/clip_frames/<clip stem>/<stem>_t<ms>.jpg; list in clip_frames/frames.csv.
"""
import argparse
import csv
from multiprocessing import Pool
from pathlib import Path

import cv2
import imagehash
import requests
from PIL import Image

from filter_frames import MIN_BEE_SHARE, MIN_BEE_SIZE, MIN_SHARPNESS, _bee_size, clip_bee_share
from label_projects import CONFIG, URL, token

ROOT = Path("queen_data")
CLIPS = ROOT / "clips"
OUT = ROOT / "clip_frames"
REPEAT = 6  # phash distance: closer to the last kept frame = near-repeat
PER_VIDEO = 150  # at most this many frames per source video, evenly spread
INSTRUCTIONS = (
    "<p>Queen visible: press <b>q</b> and draw a box around the <b>whole queen</b> (head to tip of abdomen). "
    "Zoom with the mouse wheel. Then Submit.</p>"
    "<p>No queen visible: Submit with no box. Frame unusable or you can't tell: Skip.</p>"
)


def extract(job):
    clip, start_s, link, rate = job
    cap = cv2.VideoCapture(str(CLIPS / clip))
    stem = Path(clip).stem
    d = OUT / stem
    d.mkdir(parents=True, exist_ok=True)
    rows, last, next_t = [], None, 0.0
    while cap.grab():
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if t + 1e-3 < next_t:
            continue
        next_t = t + 1 / rate
        ok, f = cap.retrieve()
        if not ok:
            break
        small = cv2.resize(f, (640, int(640 * f.shape[0] / f.shape[1])))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sharp = cv2.Laplacian(gray, cv2.CV_64F).var()
        if sharp < MIN_SHARPNESS:
            continue
        h = imagehash.phash(Image.fromarray(gray))
        if last is not None and h - last <= REPEAT:
            continue
        name = f"{stem}_t{int(t * 1000):06d}.jpg"
        cv2.imwrite(str(d / name), f, [cv2.IMWRITE_JPEG_QUALITY, 92])
        size = _bee_size(str(d / name))
        if size < MIN_BEE_SIZE:
            (d / name).unlink()
            continue
        last = h
        yt = int(start_s + t)
        rows.append({"file": f"{stem}/{name}", "clip": clip, "t_clip": f"{t:.2f}", "t_video": yt,
                     "sharpness": f"{sharp:.0f}", "bee_size": f"{size:.0f}",
                     "link": f"{link.split('&t=')[0]}&t={yt}s" if "&t=" in link else link})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video-project", type=int, default=6)
    ap.add_argument("--rate", type=float, default=1.0, help="frames per second sampled")
    ap.add_argument("--title", default="Queen: frames")
    args = ap.parse_args()
    s = requests.Session()
    s.headers["Authorization"] = f"Token {token()}"

    tasks = s.get(f"{URL}/api/tasks", params={"project": args.video_project, "page_size": 1000}).json()["tasks"]
    todo = [t for t in tasks if not t["total_annotations"] and not t["cancelled_annotations"]]
    jobs = [(t["data"]["clip"], int(t["data"]["start_s"]), t["data"]["youtube"], args.rate) for t in todo]
    print(f"{len(jobs)} unlabelled clips", flush=True)
    cv2.setNumThreads(1)
    with Pool(16) as pool:
        rows = [r for rs in pool.map(extract, jobs) for r in rs]
    print(f"{len(rows)} frames after blur/far/repeat", flush=True)
    share = clip_bee_share([str(OUT / r["file"]) for r in rows])
    rows = [r for r in rows if share[str(OUT / r["file"])] >= MIN_BEE_SHARE]
    print(f"{len(rows)} frames with bees on comb (CLIP)", flush=True)
    by_video = {}
    for r in rows:
        by_video.setdefault(r["clip"].rsplit("_", 1)[0], []).append(r)
    rows = []
    for vid, rs in by_video.items():
        step = max(1, -(-len(rs) // PER_VIDEO))
        rows += rs[::step]
    print(f"{len(rows)} frames after at most {PER_VIDEO} per video", flush=True)

    from ultralytics import YOLO, settings
    settings.update({"sync": False})
    model = YOLO("runs/v1_416/best.pt")
    for i in range(0, len(rows), 16):
        batch = rows[i:i + 16]
        for r, res in zip(batch, model.predict([str(OUT / r["file"]) for r in batch], imgsz=1280, conf=0.1,
                                                classes=[0], device=0, verbose=False)):
            r["v1_queen"] = f"{max(res.boxes.conf.tolist(), default=0):.2f}"
    rows.sort(key=lambda r: (-(float(r["v1_queen"]) >= 0.4), r["clip"], float(r["t_clip"])))
    with (OUT / "frames.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    p = s.post(f"{URL}/api/projects", json={
        "title": args.title, "label_config": CONFIG, "expert_instruction": INSTRUCTIONS,
        "show_instruction": True, "show_skip_button": True, "maximum_annotations": 1,
        "sampling": "Sequential sampling"})
    p.raise_for_status()
    pid = p.json()["id"]
    s.post(f"{URL}/api/storages/localfiles", json={
        "project": pid, "path": str(OUT.resolve()), "use_blob_urls": False,
        "title": "clip frames", "regex_filter": r".*\.jpg"}).raise_for_status()
    imp = [{"data": {
        "image": f"/data/local-files/?d=clip_frames/{r['file']}",
        "info": f"{r['link']}   ({r['t_video'] // 60}:{r['t_video'] % 60:02d})",
        "clip": r["clip"], "t_video": r["t_video"], "youtube": r["link"], "v1_queen": r["v1_queen"],
    }} for r in rows]
    for i in range(0, len(imp), 500):
        s.post(f"{URL}/api/projects/{pid}/import", json=imp[i:i + 500]).raise_for_status()
    likely = sum(float(r["v1_queen"]) >= 0.4 for r in rows)
    print(f"{args.title}: project {pid}, {len(imp)} frames ({likely} with a likely queen first)")


if __name__ == "__main__":
    main()
