# Find Queen — project intent

## What we are building
An Android app that uses the phone camera to **recognise the queen bee on a hive
frame in real time**. A beekeeper holds the phone over a frame, sees the live
camera preview, and the app draws a box around the queen as soon as she is
visible. The goal is to find the queen faster during hive inspections.

## Scan flow (Start button pipeline)
The app opens straight to the camera preview with a big **Start** button.
Pressing Start runs a staged pipeline on a single frame:

1. **Read frame** — *built.* `ImageCapture` grabs the current camera frame in
   memory (`camera/FrameGrabber.kt`), and the app shows a report: size, rotation,
   capture time, brightness and sharpness (`analysis/FrameStats.kt`). Too dark,
   too bright or blurry frames are flagged.
2. **Bee check** — *built; first model trained 2026-10-15 on 109 web photos
   (MobileNetV2, 8.9 MB float). Pipeline proof only, not field-reliable yet:
   on its own photos 90/109 confident and correct, 4 wrong, 15 unsure. Retrain
   with ~300+ per class of the user's own hive photos. Video test 2026-10-15
   (12 min inspection, 1 fps, `tools/bee_check/eval_video.py`): BEES answers
   ~89% right (false: faces, dry grass, queen excluder); frames full of bees
   only ~half BEES, ~1/3 UNSURE, ~1/5 missed.* "Are there honey bees
   (Apis mellifera carnica) on this comb frame?" (`detection/BeeChecker.kt`,
   decision rule in `analysis/BeeVerdict.kt`). Skipped if step 1 flags the frame.
   It must stay **quick, cheap on battery and reliable**: run only while the
   user has pressed Start (live mode, see below), use a small classifier
   (MobileNetV2 / EfficientNet-Lite0, ~224 px input, 2 threads), shrink the frame
   first, load the model once. Each frame is scored whole and as its centre 60%
   (`analysis/CentreCrop.kt`), the higher score wins: added 2026-10-15 after the
   first phone test (OnePlus N10, filming a monitor) where comb filling only part
   of the view sat at ~0.5; on its thumbnails the crop took green from 1/36 to
   16/36; on the inspection video it added 27 greens (19 real, 3 top-bar views,
   5 false: face, suit, grass, perforated board ×2). Costs a second model run
   (~23 ms on the N10). For reliability it answers BEES / NO_BEES /
   UNSURE: a borderline score asks the user to try another angle rather than
   guess. Model: `assets/bee_check.tflite`, labels `bees` / `no_bees`, trained
   from photos the user puts in `debug/pre-check-samples/<label>/` (the app does
   not save training photos; that was removed on purpose), see
   `tools/bee_check/README.md`.
   A photo cannot reliably identify the subspecies, so this check means
   "honey bees present", tuned to Carnica by training on Carnica colonies.
3. **Queen analysis** — *built 2026-11-28, first phone test pending.* In the live
   loop, when step 2 says BEES or UNSURE (far views of full frames often score only
   unsure), `detection/QueenDetector` runs the YOLO model on the analysis frame
   (the chosen camera resolution, letterboxed into the model's square input) and `ui/DetectionOverlay`
   draws the queen boxes over the live stream. Plain TFLite `Interpreter`, output
   decoded and NMS'd in `detection/YoloDecoder.kt` (unit-tested); input size/layout
   read from the model, so a model of another size drops in; 4 threads.
   **Confirm across frames (user decision 2026-11-30):** the queen moves slowly, so
   `analysis/QueenTracker.kt` (unit-tested) shows a queen only after 2 sightings in
   about the same place (gate: one queen size, min 6 % of the frame, growing with time
   since last seen). New candidates need score ≥ 0.40, an existing track also takes
   ≥ 0.25 (detector threshold). A queen missed by one check stays drawn **dashed**,
   then disappears; a candidate not seen again within 3 s is dropped. On a newly
   confirmed queen the border turns amber with "QUEEN" and the **phone vibrates**
   (two buzzes, at most every 3 s); the **beep** is only for bees found (scanning).

**Live mode (user decision 2026-10-15):** the camera is off (black screen)
until Start; Stop turns it off again. Start binds `camera/BeeAnalyzer.kt` to CameraX `ImageAnalysis` (Settings → camera resolution, default 1920×1440 since 2026-11-30; ~960×1280 frames since
2026-11-28, so the queen is ~40–60 px; was 480×640; keep-only-latest), which runs steps 1–3 on every frame the phone can keep up
with. A thick border around the stream shows the latest result: green bees / red no
bees / amber not sure / grey unusable frame. Only bees get a badge,
"SCANNING…"; no/unsure get no badge. The stats panel stays, with a small
"Bees NN%" line just above the Start/Stop button. The screen never
dims or sleeps while the app is open (window flag in `MainActivity`), and a beep plays when bees are found (`analysis/BeepGate.kt`). Stop unbinds
the analysis so nothing runs when idle. Emulator: ~10–28 checks/s. Open items:
smooth the result over a short window (it can flicker between frames) and cap
the check rate on the phone if battery or heat is a problem.
The bee check classifies the whole frame, so there are no per-bee boxes; boxes
come with the queen detector. `camera/FrameGrabber.kt` (single still capture)
is no longer used by the screen; keep it for a future "save snapshot".
Emulator test with video: `emulator -avd seequeen_api35 -camera-back
videofile:<h264.mp4>` (the clip loops; `test_videos/clip_test.mp4` is a 43 s cut
of the inspection video).

The preview is FIT_CENTER (whole analysed frame visible, black bars above/below on a
tall phone) so every queen box is on screen; badge + stats panel sit in the top bar.
The debug log has `queens,queen_score,queen_ms,queens_shown` columns (raw boxes ≥0.25 vs confirmed) and a `queen` event (= vibration).

## Target device: optimise for a mid-range phone
Reference phone is the user's **OnePlus Nord N10 5G**: Snapdragon 690
(2× Cortex-A77 + 6× A55, Adreno 619 GPU), 6 GB RAM, Android 10 → 11
(OxygenOS 11, no newer updates). Everything must run well on this phone.
To do when optimising:
- **Measure on this phone**, not the emulator: capture time, frame-stats time,
  bee-check and queen-analysis inference ms, RAM, battery/heat during a
  10-minute inspection. Add a simple debug readout or log for these.
- **Inference**: default to TFLite on CPU (XNNPACK), 2 threads (the two big A77
  cores). Benchmark the GPU delegate on the Adreno 619 before using it. Avoid
  NNAPI on Android 10/11 unless it measures faster and gives the same results.
- **Models**: keep the bee check ≤224 px MobileNetV2/EfficientNet-Lite0.
  Try int8 / float16 quantisation (smaller, faster on A55/A77) and keep it only
  if accuracy holds. Queen detector: smallest model that finds the queen
  reliably (e.g. 320–416 px input; tiling only if queens are too small).
- **Camera**: the camera preview uses the most power. Don't ask for full 64 MP
  stills. Cap capture resolution (~1280–1920 px long side). Pause or unbind
  the camera after a period of inactivity and when the app is in the background.
- **Memory**: reuse bitmaps and buffers instead of allocating per frame. Recycle
  the shrunk copies. Don't keep full-resolution frames around longer than needed.
- **Compatibility**: APIs must work on Android 10/11 (API 29/30). minSdk 26
  stays.

## Debug logs from the phone
The user tests the APK on the phone away from this server (no USB/adb here). The
generic helpers `tools/phone/install_apk.sh` / `collect_logs.sh` (README there) run on
the computer the phone is plugged into: they fetch the APK from this server over ssh and
ship logs back to `debug/find-queen-logs/` here (git-ignored). This repo is **public**:
keep personal setup (hosts, users, paths) out of committed files; it goes in the
git-ignored `tools/phone/.env` (template `.env.example`).
Logging is **opt-in** (user decision 2026-10-16): a **Debug** checkbox, since 2026-11-30 in the
**Settings** dialog opened by the **⋯ button next to Start** (off by default, remembered in
SharedPreferences; the button is locked while running). The same dialog sets the **camera resolution** of the
analysis frames: Low 640×480 / Medium 960×720 / High 1280×960 / Highest 1920×1440 (default,
user decision 2026-11-30; the last choice is remembered) (`camera/CameraResolution.kt`; logged
as `camera_resolution` in session.txt). The Start/Stop button shows the current choice
in its label, e.g. "Start (highest, debug)". Unchecked, nothing below is written: no logcat lines, no files, no
crash file. The user must tick Debug before a test run whose logs are wanted.
- **Logcat (stdout), tag `FindQueen`** (`debug/DebugLog.kt`): `SESSION,<id>,k=v`
  (phone, Android, app version, thresholds), `HEADER,<id>,<csv header>`,
  `FRAME,<id>,<DebugRecord csv>` (~20/s: time, fps, brightness, sharpness,
  bee score, outcome, timings, thumbnail name), `EVENT,<id>,<t_ms>,beep|stop`,
  `CRASH,...` (error level). Collect with `adb logcat -v epoch -s FindQueen:I`.
- **Files** in app storage `files/debug/<id>/`: `session.txt`, `frames.csv`,
  240×320 `thumb_<t_ms>.jpg` once a second (max 600), `crash_<time>.txt`; last 5
  sessions kept. Pull with `adb exec-out run-as mbg.lab.findqueen tar cf -
  files/debug` (debug builds only). Files are the complete copy: the phone's
  logcat buffer only holds ~1–2 min unless enlarged (`adb logcat -G 16M`).

## Must-haves
- **Real time**: live camera preview with detection boxes drawn over it. Aim for
  ≥10 detections/s on a mid-range phone; never block the preview.
- **On device, offline**: inference runs locally (TFLite). Apiaries often have no
  signal, so no network calls are needed for detection.
- **Queen only**: the model may also know `worker` / `drone`, but the app shows
  only `queen` detections, with a confidence score.
- **Works without a model**: if `assets/queen_detector.tflite` is missing, the app
  still opens the camera and shows a "No model" status instead of crashing.
- **Field friendly**: big, high-contrast overlay that is readable outdoors and
  usable with one hand (and possibly gloves).

## Nice-to-haves (later)
- Haptic/sound alert when the queen is detected.
- Torch toggle, tap-to-focus, and zoom.
- Save a snapshot of a frame with the queen marked.
- Track the queen across frames (smooth the box, reduce flicker).
- Detect marked queens (paint dot colour → year).

## Out of scope for now
- Cloud inference, accounts, or backend sync.
- iOS.

## Technical decisions (keep unless asked to change)
- Kotlin, Jetpack Compose (Material 3), single activity.
- CameraX `Preview` + `ImageAnalysis` (`STRATEGY_KEEP_ONLY_LATEST`).
- Queen detector: YOLOv8 (Ultralytics) exported to TFLite, run with the plain TFLite
  `Interpreter` (LiteRT `com.google.ai.edge.litert:litert` 1.4.x, same `org.tensorflow.lite` API) in
  `app/src/main/assets/queen_detector.tflite`, single class `queen`. Changed 2026-11-28
  from the Task Vision `ObjectDetector`: the YOLO export has no post-processing or
  metadata the Task Library can read. Since 2026-12-08 the bee check uses the `Interpreter` too
  (Task Vision and TFLite 2.16 dropped: their native libs are not 16 KB aligned, which Play
  requires from 2027-02-01; LiteRT 1.4.x is).
- minSdk 26, target/compile SDK 36 (since 2026-12-08, AGP 8.9.3), JDK 17, package `mbg.lab.findqueen`.
- Code layout: `camera/` (preview + analyzer), `detection/` (detector, models,
  coordinate mapping), `ui/` (screens, overlay). See README.md.

## The model
**Status 2026-11-30:** v2 (YOLOv8n fine-tuned from v1 at 960 px on the user's video labels +
web photos, `runs/v2_960`, early-stopped at epoch 43). Held-out videos (362 frames), 960 px:
precision 0.95, recall 0.77, mAP50 0.86 (v1: 0.90 / 0.80 / 0.88 but 2-4x more false boxes).
In the app at threshold 0.40. Emulator per queen run: ~970 ms at 960 px input, ~435 ms at 640 px.
One APK only, the default build output (`app/build/outputs/apk/debug/app-debug.apk`,
installed with `tools/phone/install_apk.sh` without arguments); no extra named APK copies.
Next: measure `queen_ms` on the N10; if too slow, re-export at 640/768 px.

**Phone test 2026-11-30 (N10, filming a monitor, adb over `tools/phone/adb_tunnel.sh`): FAILED
on dark Carnica.** Queen check 880–980 ms on the N10 (~1/s), bee check ~42 ms. Video
https://www.youtube.com/watch?v=8VtHmXoXHOo&t=780s (Nordbiene, unmarked dark queen, not in
training): the real queen got a box at 47 %, but 3 other boxes (drones / big workers, 44–61 %)
were confirmed too, two scoring higher than her. Tracking doesn't help: a still drone is found
in the same place every time. User's cue: the queen's abdomen ends in a **pointed tip**, the
look-alikes' are clearly **rounded**; at 960 px input that tip is only a few pixels.
Other ideas, not started: drone class; own Carnica footage.
Second run the same day (video playing, camera Highest → 1200×1600 on the N10, queen check
still ~900 ms): the queen was on screen ~16–25 s; the one confirmed box (19 s) was on the
**wrong place** (user), the near-queen boxes at 23–25 s (41–51 %) were not confirmed. The
debug log doesn't record box positions, so misses can't be checked from the log alone.

**Crop classifier (2026-12-08, in the app, first phone test pending):** second stage that checks
each detector box on a crop of the full camera frame (1.5× the box, 128 px, `analysis/QueenCrop.kt`,
`detection/QueenClassifier.kt`, `assets/queen_classifier.tflite`), where the pointed abdomen tip is
visible; only boxes with p(queen) ≥ 0.70 reach `QueenTracker`. Debug log: `queens_kept`, `crop_ms`.
`mine_candidates.py` ran v2 (conf ≥ 0.2) over the 4080 labelled video frames: 3989 hits on the queen,
408 boxes elsewhere (drones / big workers, 289 at ≥ 0.25). `train_crop_classifier.py`: YOLOv8n-cls,
max 80 queens per video + the look-alikes ×3 jittered, split by video (val: v2 holdout +
FfKtZnev2i4, tqQ1e5CKEls). crop_v2 (in the app) is phone-sized: each frame is shrunk so its queen is
45–110 px as in the N10's 1200×1600 frames (the videos have 81–283 px queens). Val (350 queens,
91 look-alikes) at 0.70 with the queen at 50 / 75 / 100 px: keeps 92 / 97 / 97 % of queens, drops
77 / 67 / 65 % of look-alikes. (crop_v1, full-detail crops: 92 % / 84 % at 0.70, but not phone-like.)
Small val set and none of the user's own Carnica footage. Next: phone test, check `crop_ms`.

**Open-licence retrain (2026-12-08, in the app since 2026-12-08: v2c_960 + crop_clean at 0.5, replacing v2 + crop_v2):** `not_open_videos.txt` lists the
12 standard-licence YouTube videos + the CC BY-SA Wikimedia one; `build_v2_dataset.py` /
`train_crop_classifier.py --exclude-file not_open_videos.txt` leave them out of training (held-out
ones stay for evaluation). Train then has 1802 instead of 3718 video frames and no no-queen frames.
Same held-out 362 frames: v2c_960 P 0.93 / R 0.84 / mAP50 0.91 (v2: 0.95 / 0.77 / 0.86); at conf 0.40
it finds 292 queens with 14 false boxes (v2: 258, 4). crop_clean at 0.70, queen 50 / 75 / 100 px:
keeps 83 / 94 / 96 % of queens, drops 74 / 71 / 54 % of look-alikes (crop_v2: 92 / 97 / 97, 77 / 67 / 65).
Models: `runs/v2c_960`, `runs/crop_clean` (TFLite exported).

**Status 2026-10-19:** first queen detector v1 (YOLOv8n, 416 px, `tools/queen_detector/`,
web data from Roboflow, see its README). On unseen web close-ups: queen recall 0.81,
precision 0.81. On the 12-min inspection video: 0 real queens, 4 false boxes at 640 px.
Cause: web queens fill ~26% of the photo, in the app ~4–5% (20–30 px). Next: the user's
own N10 inspection frames, labelled locally, 640 px retrain; validate on own frames only.

The model is the hard part and is not in the repo yet. It has to be trained on
labelled photos of hive frames (Roboflow / CVAT for labelling; MediaPipe Model
Maker or YOLO → TFLite with metadata for training/export). Queens are small and
surrounded by look-alike workers, so favour higher input resolution and recall
over speed when choosing a model.

## Where this repo runs (since 2026-12-03)
- **node5** (always on, 6 cores, 8 GB RAM, no GPU): main copy. Code, app builds, emulator, labelling and data.
- **node11** (GPU, usually off): training and model export only. It is started and managed from node5.
- Train: `~/start-node11.sh`, `~/bee-sync.sh push`, train on node11 over SSH, `~/bee-sync.sh pull`, shut node11 down.
- **Label Studio** runs only in MicroK8s on node5 (no local copy), VPN only, sign-in through login-gw; KEDA starts it on the first request and stops it after 8 h idle: https://labelqueen.local.mbg-lab.com
  (scripts use its API token; chart `~/mbg-lab/node5-microk8s/charts/label-studio`, data in `tools/queen_detector/queen_data/label_studio`).
- Edit code only on node5. `.venv`, `.venv-export` and `.venv-k80` exist only on node11; `.venv-label` is on both.

### Training server (node11)
node11 (from node5: `ssh root@192.168.1.11`) is
a Supermicro SuperServer 1028GR-TR: 2× Xeon E5-2680 v3 (**48 threads**), **125 GB RAM**,
~800 GB free disk, Ubuntu 22.04, kernel 5.15, shell **bash** (no zsh setup here).
- **GPUs** (driver **470**, all `*-470` packages on `apt-mark hold`; newer drivers drop the K80):
  `nvidia-smi` index 2 = **RTX A4000** 16 GB (training), 0/1/3/4 = Tesla K80 dies (old, side jobs only).
  Always set `CUDA_DEVICE_ORDER=PCI_BUS_ID`, then `CUDA_VISIBLE_DEVICES=2` for the A4000.
- **CUDA**: toolkits `/usr/local/cuda-11.4` (gcc-10 + cuDNN 8.2.2, for K80) and `/usr/local/cuda-11.8`
  (= `/usr/local/cuda`); pick one with `source <dir>/activate.sh`. No CUDA 12 (needs driver ≥525).
- **Python venvs** in `tools/queen_detector/`: `.venv` (torch 2.7.1+cu118, Ultralytics,
  yt-dlp; training on the A4000), `.venv-export` (CPU torch, TFLite/LiteRT export),
  `.venv-k80` (torch 1.12.1+cu113), `.venv-label` (Label Studio).
- **Use the cores**: CPU-bound work (video decoding, hashing) should run in parallel
  (`multiprocessing`, ~16 jobs): frame extraction went from ~1 h to 3 min.
- **sudo** does not work from Claude's shell: write a script the user runs in their own terminal.
- **No display/browser** on the server: web UIs bind to localhost and the user opens them from
  the laptop through an SSH tunnel. Label Studio runs only in MicroK8s (no local copy: one SQLite file).
- Git identity comes from this repo's local config (`blagojemi <milicevic.blagoje@gmail.com>`);
  there is no global one on node11, so don't unset it.
- Photos, videos and models stay on node5 and node11 (git-ignored under `tools/*/`), never uploaded.

## Working on this repo
- Git identity: commit only as `blagojemi <milicevic.blagoje@gmail.com>`
  (personal account, remote `github.com/blagojemi/find-bee-queen`). No work /
  company emails or names in commits or source.
- Build: `./gradlew assembleDebug`; tests: `./gradlew test`;
  install: `./gradlew installDebug`.
- Every emulator test also builds the debug APK
  (`app/build/outputs/apk/debug/app-debug.apk`); report its path and time, the
  user sideloads it onto the phone.
- Emulator AVD `seequeen_api35` exists, but real detection needs a real phone
  pointed at a frame (or test images).
- Keep pure logic (e.g. `OverlayMapper`) unit-testable without Android.
