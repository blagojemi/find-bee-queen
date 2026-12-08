"""Create the Label Studio projects for queen boxes and import video frames.

Label Studio must be running (./label_studio.sh). Images are served from
queen_data/ through a Local Files storage, so nothing is copied or uploaded.

    .venv/bin/python label_projects.py

Projects:
  Queen: confirmed  frames from confirmed queen time ranges (kinds queen, queen_near)
  Queen: search     the remaining frames of the videos most like the app's view
Draw a box around the queen. No queen in the frame: submit with no box (it
becomes a "no queen" example). Unusable frame (blur, hands, no comb): Skip.
"""
import csv
import os
from pathlib import Path

import requests

URL = os.environ.get("LS_URL", "https://labelqueen.local.mbg-lab.com")  # MicroK8s on node5, see CLAUDE.md
CREDS = Path.home() / ".config/find-queen/label_studio.env"
FRAMES = Path("queen_data/video_frames").resolve()

# Videos that look most like a phone held over a crowded frame.
SEARCH_VIDEOS = [
    "YUUVp7YNEd0", "MHDjk2BQm9k", "8VtHmXoXHOo", "XqsVEQueczk", "xBBvhFJesDo",
    "Et1yaCX3qtg", "KuaMw4kqZeU", "_G73kNpp-ME", "OQpT_5aczbY", "Bgq093-lix8",
    "vSVkMQh3dUw", "kEltICQnp74", "Q-iJWYEpeTU", "juQTZmG4eiY", "xY663oR7Y28",
]

CONFIG = """<View>
  <Text name="info" value="$info"/>
  <Image name="image" value="$image" zoom="true" zoomControl="true" rotateControl="false"/>
  <RectangleLabels name="label" toName="image">
    <Label value="queen" background="#ff2d8a" hotkey="q"/>
  </RectangleLabels>
</View>"""

INSTRUCTIONS = (
    "<p>Draw a box tightly around the <b>queen</b> (press <b>q</b>, then drag). "
    "Zoom with the mouse wheel; the queen is often small.</p>"
    "<p><b>No queen</b> in this frame: Submit without a box.<br>"
    "<b>Unusable</b> (blurry, hand or glove in front, no comb): Skip.</p>"
)


def token():
    for line in CREDS.read_text().splitlines():
        if line.startswith("LS_TOKEN="):
            return line.split("=", 1)[1]
    raise SystemExit(f"No LS_TOKEN in {CREDS}; start ./label_studio.sh first")


def main():
    s = requests.Session()
    s.headers["Authorization"] = f"Token {token()}"
    # frames_clean.csv: after filter_frames.py (no blur, low resolution or non-bee frames)
    rows = list(csv.DictReader(open(FRAMES / "frames_clean.csv")))
    existing = {p["title"]: p["id"] for p in s.get(f"{URL}/api/projects?page_size=100").json()["results"]}

    plan = {
        "Queen: confirmed": [r for r in rows if r["kind"] in ("queen", "queen_near")],
        "Queen: search": [r for r in rows if r["kind"] == "other" and r["video"] in SEARCH_VIDEOS],
    }
    for title, chosen in plan.items():
        if title in existing:
            print(f"{title}: exists (id {existing[title]}), not touched")
            continue
        p = s.post(f"{URL}/api/projects", json={
            "title": title, "label_config": CONFIG, "expert_instruction": INSTRUCTIONS,
            "show_instruction": True, "show_skip_button": True,
            "maximum_annotations": 1, "sampling": "Sequential sampling",
        })
        p.raise_for_status()
        pid = p.json()["id"]
        st = s.post(f"{URL}/api/storages/localfiles", json={
            "project": pid, "path": str(FRAMES), "use_blob_urls": False,
            "title": "video frames", "regex_filter": r".*\.jpg",
        })
        st.raise_for_status()
        chosen.sort(key=lambda r: (r["video"], float(r["t_s"])))
        tasks = [{"data": {
            "image": f"/data/local-files/?d=video_frames/{r['file']}",
            "info": f"{r['video']}  t={float(r['t_s']):.1f}s  ({r['kind']})  {r['url']}",
            "video": r["video"], "t_s": r["t_s"], "kind": r["kind"],
        }} for r in chosen]
        imp = s.post(f"{URL}/api/projects/{pid}/import", json=tasks)
        imp.raise_for_status()
        print(f"{title}: project {pid}, {imp.json().get('task_count', len(tasks))} tasks")


if __name__ == "__main__":
    main()
