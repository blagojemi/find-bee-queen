# Find Queen

Android app that spots the **queen bee** on a hive frame through the phone camera,
in real time, on the device.

![Start screen, Settings, scanning a frame with bees, queen found](docs/screenshots.jpg)

Start screen · Settings (camera resolution, debug log) · bees found, looking for the queen ·
queen confirmed (amber border, box with score, the phone vibrates). Emulator, camera fed from
videos licensed [CC BY](https://creativecommons.org/licenses/by/3.0/): scanning from
["Inspecting this season's swarms and marking the queens with Dr. Lin Chia-Hua"](https://www.youtube.com/watch?v=tqQ1e5CKEls&t=64s)
by Weekend Beekeeper; the queen (dark Carnica, marked with a blue dot) from
["Bienen-Königin beim Eierlegen"](https://www.youtube.com/watch?v=Et1yaCX3qtg&t=63s) by world of bees,
zoomed in around her.

Training data and its licences: [CREDITS.md](CREDITS.md). Privacy: [PRIVACY.md](PRIVACY.md).

## Stack
- Kotlin, Jetpack Compose (Material 3)
- CameraX: preview plus `ImageAnalysis` frames
- LiteRT (TensorFlow Lite) `Interpreter`: YOLOv8 queen detector, crop classifier and bee check, all on-device
- minSdk 26, target/compile SDK 36, AGP 8.9, Gradle 8.11 (wrapper), JDK 17

## Layout
```
app/src/main/java/mbg/lab/findqueen/
├── MainActivity.kt
├── analysis/    FrameStats + FrameReport (step 1), BeeVerdict (step 2 decision)
├── camera/      CameraPreview, FrameGrabber (Start → one frame), QueenAnalyzer (live)
├── detection/   BeeChecker (step 2), QueenDetector (step 3), OverlayMapper
└── ui/          FindQueenApp (permissions), ScanScreen (Start pipeline), DetectionOverlay
app/src/main/assets/bee_check.tflite        ← train with tools/bee_check/
app/src/main/assets/queen_detector.tflite   ← not committed yet, add your model
```

## Model
Three TFLite models in `app/src/main/assets/` (all optional; without the queen detector the app
still shows the camera and says "No model"):
- `bee_check.tflite`: bees / no bees on the whole frame (`tools/bee_check/`).
- `queen_detector.tflite`: YOLOv8n, single class `queen`, 960 px input (`tools/queen_detector/`).
- `queen_classifier.tflite`: queen / not queen on a crop around each detector box.

The queen models are trained only on openly licensed data (Roboflow CC BY 4.0 datasets and
CC BY videos, see [CREDITS.md](CREDITS.md)); videos under other licences are listed in
`tools/queen_detector/not_open_videos.txt` and left out with `--exclude-file`.

## Build
```bash
# needs JDK 17 and the Android SDK (set sdk.dir in local.properties or ANDROID_HOME)
./gradlew assembleDebug
./gradlew test
./gradlew installDebug
```
Or open the folder in Android Studio.

## Release
Google Play needs a signed App Bundle. The upload key lives outside the repo, in
`~/.config/find-queen/upload.properties` (or the file named by `FIND_QUEEN_SIGNING`):
```properties
storeFile=/path/to/upload-keystore.jks
storePassword=...
keyAlias=upload
keyPassword=...
```
```bash
./gradlew bundleRelease   # app/build/outputs/bundle/release/app-release.aab
```
Without that file the release build is unsigned. Raise `versionCode` for every upload.
