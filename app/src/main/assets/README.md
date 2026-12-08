Models the app loads from here (all optional; the app says "no model" if missing):

- `bee_check.tflite` — step 2, bee check. Float image classifier (MediaPipe Model Maker, pixels
  0..1), labels `bees` / `no_bees`. Train it with `tools/bee_check/` (see its README).

- `queen_detector.tflite` — step 3, queen analysis. YOLOv8n exported to TFLite (no metadata,
  decoded in `YoloDecoder`), single class `queen`, now v2c_960 (open-licence data only).

- `queen_classifier.tflite` — step 3, second stage: queen / not_queen on a crop of each
  queen box (YOLOv8n-cls, 128 px, from `tools/queen_detector/train_crop_classifier.py`), now
  crop_clean. Missing: every detector box goes to the tracker unchecked.
