"""Label Studio project for marking the queen in video clips (segment_videos.py output).

    .venv/bin/python video_project.py [--title "Queen: video"]

One task per clip from queen_data/clips/segments.csv. The task header shows the full
YouTube link with the clip's start time, so the clip can be compared with the original.
Draw a box on the queen where she appears and on a few more frames as she moves;
Label Studio interpolates between keyframes. No queen in the clip: Submit empty.
"""
import argparse
import csv
from pathlib import Path

import requests

from label_projects import URL, token

CLIPS = Path("queen_data/clips").resolve()
FPS = 30  # segment_videos.FPS
CONFIG = f"""<View>
  <Header value="$info"/>
  <HyperText name="link" value="$link_html"/>
  <Video name="video" value="$video" framerate="{FPS}"/>
  <VideoRectangle name="box" toName="video"/>
  <Labels name="videoLabels" toName="video">
    <Label value="queen" background="#ff2d8a" hotkey="q"/>
  </Labels>
</View>"""
INSTRUCTIONS = (
    "<p>Play or drag the timeline. When you see the queen: pause, press <b>q</b>, draw a box on her. "
    "When she moves, go a bit later, drag the box onto her again (a new keyframe); the box is "
    "interpolated in between. Where she leaves the view or is hidden, switch interpolation off at "
    "that keyframe (the box ends there).</p>"
    "<p>No queen in the whole clip: Submit with no box. Clip unusable: Skip.</p>"
)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--title", default="Queen: video")
    ap.add_argument("--only", help="comma list of video ids: add just their clips to the project "
                    "with this title if it exists (new videos added later)")
    args = ap.parse_args()
    rows = list(csv.DictReader(open(CLIPS / "segments.csv")))
    if args.only:
        rows = [r for r in rows if r["video"] in set(args.only.split(","))]

    s = requests.Session()
    s.headers["Authorization"] = f"Token {token()}"
    existing = {p["title"]: p["id"] for p in s.get(f"{URL}/api/projects?page_size=100").json()["results"]}
    if args.only and args.title in existing:
        pid = existing[args.title]
    else:
        p = s.post(f"{URL}/api/projects", json={
            "title": args.title, "label_config": CONFIG, "expert_instruction": INSTRUCTIONS,
            "show_instruction": True, "show_skip_button": True, "maximum_annotations": 1,
            "sampling": "Sequential sampling"})
        p.raise_for_status()
        pid = p.json()["id"]
        s.post(f"{URL}/api/storages/localfiles", json={
            "project": pid, "path": str(CLIPS), "use_blob_urls": False,
            "title": "clips", "regex_filter": r".*\.mp4"}).raise_for_status()
    tasks = [{"data": {
        "video": f"/data/local-files/?d=clips/{r['clip']}",
        "info": f"{r['video']}  {int(r['start_s']) // 60}:{int(r['start_s']) % 60:02d}–"
                f"{int(r['end_s']) // 60}:{int(r['end_s']) % 60:02d}  ({r['length_s']} s)  {r['title'][:60]}",
        "link_html": f'<a href="{r["link"]}" target="_blank">{r["link"]}</a>',
        "youtube": r["link"], "clip": r["clip"], "start_s": r["start_s"], "end_s": r["end_s"],
    }} for r in rows]
    s.post(f"{URL}/api/projects/{pid}/import", json=tasks).raise_for_status()
    print(f"{args.title}: project {pid}, {len(tasks)} clips")


if __name__ == "__main__":
    main()
