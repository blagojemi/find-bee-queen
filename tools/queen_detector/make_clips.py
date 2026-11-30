"""Cut short clips around the queen sightings for labelling in video (Label Studio).

    .venv/bin/python make_clips.py

Confirmed ranges get 5 s before/after; start-only sightings get 5 s before to 30 s after.
Low-res videos (<720 p) and in-hand scenes (extract_frames.EXCLUDE) are left out.
Clips: queen_data/clips/<id>_<start>-<end>.mp4, 30 fps constant, H.264 with a keyframe
every 0.5 s so scrubbing in the browser is smooth.
"""
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path

import imageio_ffmpeg

from extract_frames import EXCLUDE, parse_ranges

ROOT = Path("queen_data")
OUT = ROOT / "clips"
FPS = 30


def cut(job):
    vid, a, b = job
    dest = OUT / f"{vid}_{a:04d}-{b:04d}.mp4"
    if not dest.exists():
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-ss", str(a),
                        "-i", str(ROOT / "videos" / f"{vid}.mp4"), "-t", str(b - a), "-an",
                        "-vf", f"fps={FPS},scale=-2:'min(1080,ih)'", "-c:v", "libx264", "-preset", "fast",
                        "-crf", "22", "-g", str(FPS // 2), "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(dest)], check=True)
    return dest


def jobs():
    for p in sorted((ROOT / "videos").glob("*.json")):
        m = json.loads(p.read_text())
        text = m.get("Queen visible (time ranges)", "")
        if "HARD NEGATIVE" in text or (m.get("height") or 0) < 720:
            continue
        ranges, starts = parse_ranges(text)
        spans = [(r[0] - 5, r[1] + 5) for r in ranges] + [(s - 5, s + 30) for s in starts]
        for a, b in spans:
            a, b = max(0, int(a)), int(b)
            if any(ea <= a and b <= eb for ea, eb in EXCLUDE.get(m["id"], [])):
                continue
            yield m["id"], a, b


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    js = list(jobs())
    with Pool(8) as pool:
        for d in pool.imap(cut, js):
            print(d)


if __name__ == "__main__":
    main()
