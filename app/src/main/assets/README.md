Models the app loads from here (all optional; the app says "no model" if missing):

- `bee_check.tflite` — step 2, bee check. TFLite image classifier with metadata,
  labels `bees` / `no_bees`. Train it with `tools/bee_check/` (see its README).

- `queen_detector.tflite` — step 3, queen analysis. TFLite object-detection model
  with metadata (e.g. exported from MediaPipe Model Maker, or YOLO → TFLite with
  metadata attached), with at least a `queen` label.

- `queen_classifier.tflite` — step 3, second stage: queen / not_queen on a crop of each
  queen box (YOLOv8n-cls, 128 px, from `tools/queen_detector/train_crop_classifier.py`).
  Missing: every detector box goes to the tracker unchecked.
