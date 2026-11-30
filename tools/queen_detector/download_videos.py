"""Download the inspection videos listed in queen_bee_videos.csv.

    .venv/bin/python download_videos.py                 # all rows
    .venv/bin/python download_videos.py --only q0TTh80xm5k,YUUVp7YNEd0

Saves video only (no audio), up to 1080p, as H.264 MP4 so OpenCV can read it,
to <out>/videos/<id>.mp4, plus <id>.json with title, channel, licence and URL.
Anything that isn't H.264 (e.g. Commons WebM) is converted with the ffmpeg
bundled in imageio-ffmpeg. Reruns skip videos that are already there.
"""
import argparse
import csv
import json
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
import yt_dlp

FORMAT = ("bv*[height<=1080][vcodec^=avc1]/bv*[height<=1080]/"
          "b[height<=1080]/bv*/b")


def video_id(url: str) -> str:
    m = re.search(r"[?&]v=([\w-]{11})", url)
    if m:
        return m.group(1)
    return re.sub(r"[^\w.-]+", "_", url.rstrip("/").split("/")[-1].split(":")[-1])


def to_h264(src: Path, dest: Path):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-i", str(src), "-an",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-pix_fmt", "yuv420p", str(dest)], check=True)


def is_h264(path: Path) -> bool:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    return "Video: h264" in r.stderr


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", default="../../queen_bee_videos.csv")
    ap.add_argument("--out", default="queen_data")
    ap.add_argument("--only", help="comma list of video ids")
    args = ap.parse_args()

    out = Path(args.out) / "videos"
    out.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(args.list, encoding="utf-8")))
    only = set(args.only.split(",")) if args.only else None
    ok, failed = [], []
    for row in rows:
        url = row["Link"].strip()
        vid = video_id(url)
        if only and vid not in only:
            continue
        dest = out / f"{vid}.mp4"
        if dest.exists():
            ok.append(vid)
            continue
        tmp = out / f"{vid}.download"
        opts = {"format": FORMAT, "outtmpl": str(tmp) + ".%(ext)s", "quiet": True,
                "no_warnings": True, "noprogress": True, "retries": 5,
                "sleep_interval_requests": 1}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
            got = next(out.glob(f"{vid}.download.*"))
            if got.suffix == ".mp4" and is_h264(got):
                got.rename(dest)
            else:
                to_h264(got, dest)
                got.unlink()
            meta = {k: row[k] for k in row}
            meta.update({"id": vid, "width": info.get("width"), "height": info.get("height"),
                         "fps": info.get("fps"), "duration_s": info.get("duration"),
                         "uploader": info.get("uploader"), "license_reported": info.get("license")})
            (out / f"{vid}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
            print(f"ok   {vid}  {info.get('width')}x{info.get('height')}  {info.get('duration')} s  {row['Title'][:50]}")
            ok.append(vid)
        except Exception as e:
            for p in out.glob(f"{vid}.download*"):
                p.unlink()
            print(f"FAIL {vid}  {str(e)[:200]}")
            failed.append((vid, str(e)[:300]))
    print(f"\n{len(ok)} videos ready in {out}, {len(failed)} failed")
    for vid, err in failed:
        print(f"  {vid}: {err}")


if __name__ == "__main__":
    main()
