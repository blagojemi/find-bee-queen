"""Find the parts of each video where bees on a comb frame fill the view, and cut them as clips.

    CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 .venv/bin/python segment_videos.py

Each video (>= 720p) is sampled once a second (time from the stream's own timestamps,
so it matches YouTube). CLIP scores every sample as "bees on comb" vs face, suit, hive
box, grass, title ... (prompts from filter_frames.py). Seconds above MIN_SHARE (median of
3) form segments; gaps up to MAX_GAP s are bridged, segments shorter than MIN_LEN s
dropped, longer than MAX_LEN s split. Output:
  queen_data/clips/<id>_<start>-<end>.mp4   30 fps, keyframe every 0.5 s
  queen_data/clips/segments.csv             video, start_s, end_s, clip, youtube link with &t=
"""
import csv
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

ROOT = Path("queen_data")
OUT = ROOT / "clips"
MIN_SHARE, MAX_GAP, MIN_LEN, MAX_LEN, FPS = 0.6, 3, 5, 120, 30


def sample(meta_path):
    m = json.loads(Path(meta_path).read_text())
    cap = cv2.VideoCapture(str(ROOT / "videos" / f"{m['id']}.mp4"))
    out, next_t = [], 0.0
    while cap.grab():
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if t + 1e-3 < next_t:
            continue
        next_t = np.floor(t) + 1
        ok, f = cap.retrieve()
        if not ok:
            break
        f = cv2.resize(f, (400, int(400 * f.shape[0] / f.shape[1])), interpolation=cv2.INTER_AREA)
        out.append((round(t, 2), cv2.imencode(".jpg", f)[1].tobytes()))
    return m, out


def clip_shares(samples):
    import open_clip
    import torch
    from PIL import Image
    from filter_frames import BEE_PROMPTS, OTHER_PROMPTS
    model, _, pre = open_clip.create_model_and_transforms("ViT-L-14", pretrained="laion2b_s32b_b82k")
    model = model.cuda().eval()
    tok = open_clip.get_tokenizer("ViT-L-14")
    res = []
    with torch.no_grad(), torch.autocast("cuda"):
        txt = model.encode_text(tok(BEE_PROMPTS + OTHER_PROMPTS).cuda())
        txt = txt / txt.norm(dim=-1, keepdim=True)
        for i in range(0, len(samples), 128):
            ims = [Image.fromarray(cv2.cvtColor(cv2.imdecode(np.frombuffer(j, np.uint8), 1), cv2.COLOR_BGR2RGB))
                   for _, j in samples[i:i + 128]]
            f = model.encode_image(torch.stack([pre(x) for x in ims]).cuda())
            f = f / f.norm(dim=-1, keepdim=True)
            res += (100 * f @ txt.T).softmax(-1)[:, :len(BEE_PROMPTS)].sum(-1).float().tolist()
    return res


def segments(times, shares):
    s = np.array(shares)
    s = np.array([np.median(s[max(0, i - 1):i + 2]) for i in range(len(s))])
    segs = []
    for t, ok in zip(times, s >= MIN_SHARE):
        if not ok:
            continue
        if segs and t - segs[-1][1] <= MAX_GAP + 1:
            segs[-1][1] = t
        else:
            segs.append([t, t])
    out = []
    for a, b in segs:
        b += 1
        if b - a < MIN_LEN:
            continue
        while b - a > MAX_LEN * 1.5:
            out.append((a, a + MAX_LEN))
            a += MAX_LEN
        out.append((a, b))
    return [(int(a), int(np.ceil(b))) for a, b in out]


def cut(job):
    vid, a, b = job
    dest = OUT / f"{vid}_{a:04d}-{b:04d}.mp4"
    if not dest.exists():
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y",
                        "-i", str(ROOT / "videos" / f"{vid}.mp4"), "-ss", str(a), "-t", str(b - a), "-an",
                        "-vf", f"fps={FPS},scale=-2:'min(1080,ih)'", "-c:v", "libx264", "-preset", "fast",
                        "-crf", "22", "-g", str(FPS // 2), "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(dest)], check=True)
    return dest


def link(url, a):
    if "youtube.com" in url or "youtu.be" in url:
        return f"{url}{'&' if '?' in url else '?'}t={a}s"
    return url


def main():
    metas = [p for p in sorted((ROOT / "videos").glob("*.json"))
             if (json.loads(p.read_text()).get("height") or 0) >= 720]
    cv2.setNumThreads(1)
    with Pool(16) as pool:
        per_video = pool.map(sample, metas)
    flat = [s for _, ss in per_video for s in ss]
    print(f"{len(metas)} videos, {len(flat)} seconds sampled; CLIP ...", flush=True)
    shares = clip_shares(flat)
    OUT.mkdir(parents=True, exist_ok=True)
    rows, jobs, i = [], [], 0
    for m, ss in per_video:
        sh = shares[i:i + len(ss)]
        i += len(ss)
        for a, b in segments([t for t, _ in ss], sh):
            jobs.append((m["id"], a, b))
            rows.append({"video": m["id"], "start_s": a, "end_s": b, "length_s": b - a,
                         "clip": f"{m['id']}_{a:04d}-{b:04d}.mp4", "link": link(m["Link"].strip(), a),
                         "title": m.get("Title", "")})
    with Pool(8) as pool:
        pool.map(cut, jobs)
    with (OUT / "segments.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} clips, {sum(r['length_s'] for r in rows) / 60:.0f} min, "
          f"from {len({r['video'] for r in rows})} videos -> {OUT}/segments.csv")


if __name__ == "__main__":
    main()
