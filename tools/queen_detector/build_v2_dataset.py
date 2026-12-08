"""Build the v2 training set: web photos + the user's queen boxes from video.

    .venv/bin/python build_v2_dataset.py [--holdout ucICJ4CSpJE,OQpT_5aczbY,q0TTh80xm5k]

Single class `queen` (the app shows only queens).
  train   web train (queen boxes only; their worker-only photos act as negatives)
          + video frames (export_video_labels.py -> queen_data/vframes) x REPEAT
          + still frames boxed in the old "Queen: confirmed" project (ls_export_p3_full_*.json) x REPEAT
          + confirmed no-queen video frames as background
  real    video frames of the --holdout videos: never trained on. Mostly whole frames seen from
          a distance, i.e. the case v1 failed on; used for model selection (val in data.yaml)
  webval  web val, webtest  web test (for comparison with v1)
Split by video, so no frame of a held-out video leaks into train. Files are symlinks.
"""
import argparse
import csv
import json
import shutil
from pathlib import Path

ROOT = Path("queen_data")
WEB = ROOT / "merged"
VF = ROOT / "vframes"
P3 = sorted(ROOT.glob("ls_export_p3_full_*.json"))
OUT = ROOT / "v2"
REPEAT = 2


def link(src: Path, img_dir: Path, lbl_dir: Path, name: str, lines):
    (img_dir / name).symlink_to(src.resolve())
    (lbl_dir / (Path(name).stem + ".txt")).write_text("".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--holdout", default="ucICJ4CSpJE,OQpT_5aczbY,q0TTh80xm5k",
                    help="comma list of video ids kept out of training")
    ap.add_argument("--exclude-file", help="video ids (one per line, # comments) left out of train, "
                    "e.g. not_open_videos.txt; held-out ones stay in real for comparison")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    holdout = set(args.holdout.split(","))
    exclude = {l.strip() for l in open(args.exclude_file) if l.strip() and not l.startswith("#")} \
        if args.exclude_file else set()
    out = Path(args.out)

    if out.exists():
        shutil.rmtree(out)
    dirs = {}
    for split in ("train", "real", "webval", "webtest"):
        dirs[split] = (out / "images" / split, out / "labels" / split)
        for d in dirs[split]:
            d.mkdir(parents=True)
    n = {k: 0 for k in ("web", "video", "video_real", "p3", "neg")}

    for split, dest in (("train", "train"), ("val", "webval"), ("test", "webtest")):
        for img in (WEB / "images" / split).iterdir():
            lbl = WEB / "labels" / split / (img.stem + ".txt")
            lines = [l + "\n" for l in (lbl.read_text().splitlines() if lbl.exists() else [])
                     if l.split() and l.split()[0] == "0"]
            link(img, *dirs[dest], img.name, lines)
            n["web"] += dest == "train"

    for r in csv.DictReader(open(VF / "manifest.csv")):
        if r["drop"]:
            continue
        src = VF / "images" / r["file"]
        lines = (VF / "labels" / (src.stem + ".txt")).read_text().splitlines(keepends=True)
        if r["video"] in holdout:
            link(src, *dirs["real"], f"vid_{src.name}", lines)
            n["video_real"] += 1
        elif r["video"] in exclude:
            continue
        elif r["kind"] == "neg":
            link(src, *dirs["train"], f"neg_{src.name}", [])
            n["neg"] += 1
        else:
            for i in range(REPEAT):
                link(src, *dirs["train"], f"vid_{src.stem}_r{i}{src.suffix}", lines)
            n["video"] += 1

    for task in json.load(open(P3[-1])) if P3 else []:
        done = [a for a in task["annotations"] if not a.get("was_cancelled") and a["result"]]
        if not done or task["data"]["video"] in holdout | exclude:
            continue
        src = ROOT / task["data"]["image"].split("d=", 1)[1]
        lines = []
        for res in done[-1]["result"]:
            if res.get("type") != "rectanglelabels":
                continue
            v = res["value"]
            cx, cy = (v["x"] + v["width"] / 2) / 100, (v["y"] + v["height"] / 2) / 100
            lines.append(f"0 {cx:.6f} {cy:.6f} {v['width'] / 100:.6f} {v['height'] / 100:.6f}\n")
        for i in range(REPEAT):
            link(src, *dirs["train"], f"p3_{src.stem}_r{i}{src.suffix}", lines)
        n["p3"] += 1

    (out / "data.yaml").write_text(
        f"path: {out.resolve()}\ntrain: images/train\nval: images/real\ntest: images/webtest\n"
        "names:\n  0: queen\n")
    (out / "webval.yaml").write_text(
        f"path: {out.resolve()}\ntrain: images/train\nval: images/webval\nnames:\n  0: queen\n")
    print(f"train: {n['web']} web + {n['video']} video frames x{REPEAT} + {n['p3']} still frames x{REPEAT} "
          f"+ {n['neg']} negatives; real (held out {sorted(holdout)}): {n['video_real']}")
    for split in dirs:
        print(f"  {split:7s} {sum(1 for _ in dirs[split][0].iterdir())} images")


if __name__ == "__main__":
    main()
