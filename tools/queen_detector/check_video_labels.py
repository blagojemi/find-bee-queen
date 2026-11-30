"""Check the queen boxes drawn in the Label Studio video project.

    .venv/bin/python check_video_labels.py [--project 6] [--out DIR]

Exports the project, prints one line per labelled clip (keyframes, span, box sizes,
warnings) and writes a contact sheet per clip to --out: keyframes spread over the
clip, each as a crop around the box at full resolution.
Labelling rule: one box per queen, moved onto her at least once a second while she is
visible. When she disappears the labeller stops adding keyframes; when she is back the
same box is dragged onto her. On export, frames between keyframes more than HIDDEN_S
apart count as "queen not visible" and are left out; so is everything after the last
keyframe.
Warnings: tiny regions (accidental clicks, dropped on export), rotated boxes,
regions overlapping in time, long gaps between keyframes, box jumps.
"""
import argparse
import json
from pathlib import Path

import cv2
import requests

from label_projects import URL, token

CLIPS = Path("queen_data/clips")
TINY = 1.0         # % of width/height: smaller regions are accidental
HIDDEN_S = 1.5     # keyframes further apart: queen not visible in between (dropped on export)
JUMP = 0.25        # warn when the box centre moves more than this share of the frame between keyframes


def regions(annotation):
    return [r for r in annotation["result"] if r["type"] == "videorectangle"]


def real(r):
    seq = r["value"]["sequence"]
    return max(k["width"] for k in seq) >= TINY and max(k["height"] for k in seq) >= TINY


def sheet(clip: Path, seq, dest: Path, n=12):
    cap = cv2.VideoCapture(str(clip))
    pick = [seq[round(i * (len(seq) - 1) / max(1, n - 1))] for i in range(min(n, len(seq)))]
    tiles = []
    for k in pick:
        cap.set(cv2.CAP_PROP_POS_FRAMES, k["frame"] - 1)
        ok, f = cap.read()
        if not ok:
            continue
        H, W = f.shape[:2]
        x, y, w, h = (int(k["x"] / 100 * W), int(k["y"] / 100 * H),
                      int(k["width"] / 100 * W), int(k["height"] / 100 * H))
        cv2.rectangle(f, (x, y), (x + w, y + h), (255, 0, 255), 2)
        side = max(300, int(max(w, h) * 2.2))
        cx, cy = x + w // 2, y + h // 2
        c = f[max(0, cy - side // 2):cy + side // 2, max(0, cx - side // 2):cx + side // 2]
        c = cv2.resize(c, (300, 300))
        cv2.putText(c, f"f{k['frame']}{'' if k['enabled'] else ' off'}", (5, 22), 0, 0.6, (0, 255, 255), 2)
        tiles.append(c)
    while len(tiles) % 4:
        tiles.append(tiles[0] * 0)
    cv2.imwrite(str(dest), cv2.vconcat([cv2.hconcat(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", type=int, default=6)
    ap.add_argument("--out", default="queen_data/label_checks")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    r = requests.get(f"{URL}/api/projects/{args.project}/export", params={"exportType": "JSON"},
                     headers={"Authorization": f"Token {token()}"}, timeout=120)
    r.raise_for_status()
    tasks = [t for t in r.json() if t["annotations"]]
    print(f"{len(tasks)} clips labelled")
    for t in sorted(tasks, key=lambda t: t["id"]):
        a = t["annotations"][-1]
        clip = t["data"]["clip"]
        link = t["data"].get("youtube", "")
        if a.get("was_cancelled"):
            print(f"\n{clip}  SKIPPED  {link}")
            continue
        regs = regions(a)
        good = [g for g in regs if real(g)]
        if not good:
            print(f"\n{clip}  no queen  {link}")
            continue
        warn = []
        if len(regs) > len(good):
            warn.append(f"{len(regs) - len(good)} tiny region(s), dropped")
        # One region per sighting: when the queen is lost the labeller just draws a new
        # region where she reappears. Only regions overlapping in time are suspicious.
        spans = sorted((min(k["frame"] for k in g["value"]["sequence"]),
                        max(k["frame"] for k in g["value"]["sequence"])) for g in good)
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            if b0 <= a1:
                warn.append(f"regions overlap f{b0}-f{min(a1, b1)}: two boxes on one frame?")
        for g in good:
            seq = sorted(g["value"]["sequence"], key=lambda k: k["frame"])
            hidden = []
            fps = seq[-1]["frame"] / seq[-1]["time"] if seq[-1].get("time") else 30
            n_frames = g["value"].get("framesCount")
            if any(abs(k.get("rotation", 0)) > 0.5 for k in seq):
                warn.append("rotated box")
            for k0, k1 in zip(seq, seq[1:]):
                if k0["enabled"] and (k1["frame"] - k0["frame"]) / fps > HIDDEN_S:
                    hidden.append(f"f{k0['frame']}-f{k1['frame']}")
                d = (((k1["x"] + k1["width"] / 2) - (k0["x"] + k0["width"] / 2)) ** 2 +
                     ((k1["y"] + k1["height"] / 2) - (k0["y"] + k0["height"] / 2)) ** 2) ** 0.5 / 100
                if d > JUMP and k0["enabled"] and (k1["frame"] - k0["frame"]) / fps <= HIDDEN_S:
                    warn.append(f"jump f{k0['frame']}-f{k1['frame']}")
            w = [k["width"] for k in seq]
            h = [k["height"] for k in seq]
            dest = out / f"{Path(clip).stem}_r{good.index(g)}.jpg"
            sheet(CLIPS / clip, seq, dest)
            print(f"\n{clip}  {link}\n  keyframes {len(seq)}, f{seq[0]['frame']}-f{seq[-1]['frame']} of {n_frames}, "
                  f"off {sum(not k['enabled'] for k in seq)}, box w {min(w):.1f}-{max(w):.1f}% "
                  f"h {min(h):.1f}-{max(h):.1f}%  -> {dest}")
            if hidden:
                print(f"  not visible (dropped): {', '.join(hidden)}")
        for x in warn:
            print(f"  ! {x}")


if __name__ == "__main__":
    main()
