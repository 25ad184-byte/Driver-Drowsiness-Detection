# Driver Drowsiness Detection — DriveSafe AI

A local-first college project that analyses a live webcam stream using MediaPipe face landmarks, eye aspect ratio (EAR), blink timing, mouth opening, head pose and a temporal risk engine. The dashboard is served by Flask and opened automatically.

> **Safety note:** This is an experimental academic prototype, not a certified driver-monitoring or medical device. Do not use it as the sole safety system while driving. Test while parked. Never look at the screen while driving.

## 1. Windows 11 + VS Code quick start

**Recommended:** 64-bit Python 3.11 and Google Chrome or Microsoft Edge.

1. Extract `DriveSafe_AI_Complete.zip` to a normal folder (not inside the ZIP preview).
2. Open the `DriveSafe_AI` folder in VS Code.
3. Double-click **`run.bat`** in File Explorer, or right-click it and choose **Run**.
4. On first run, the script creates `.venv`, installs the pinned requirements and starts the Flask server. An internet connection is needed for package installation and the first MediaPipe face-landmarker model download.
5. The dashboard opens in your default browser. If it does not, open the local address printed in the terminal (normally `http://127.0.0.1:5000`).
6. Click **Start Monitoring** and allow camera permission in the browser.

No terminal commands need to be typed for normal startup. Keep the black terminal window open while using the dashboard. Close it with Ctrl+C or close the window when finished.

### VS Code run option

Open `main.py` and select the interpreter `.venv\Scripts\python.exe` (after the first `run.bat` run). Then use **Run Python File**. The browser is opened automatically. `run.bat` is the easiest first-run option because it creates the environment and installs dependencies.

## 2. Webcam permissions and troubleshooting

- Use Chrome or Edge at `http://127.0.0.1:5000`; camera access is not available in a VS Code HTML preview.
- Allow camera permission when prompted. If permission was denied, use the site icon beside the address bar, allow Camera, and reload.
- Close Windows Camera, Teams, Zoom and other applications that may be using the webcam.
- Face the camera, keep both eyes visible and use steady front lighting.
- Keep the dashboard tab visible during monitoring. Browsers can throttle background tabs.
- If the face model cannot download, check internet access and restart. The file is downloaded automatically to `models/face_landmarker.task`.
- The alarm is generated in the browser using Web Audio. Click **Start Monitoring** (or **Test alarm**) once to enable browser audio.
- If packages fail to install, confirm Python is 64-bit 3.11 and retry `run.bat` with internet access.

## 3. What is connected

- **Webcam:** browser `getUserMedia()` captures real camera frames; JPEG frames are posted to the local Flask API.
- **Face / eyes / mouth:** MediaPipe Face Landmarker provides facial landmarks and blendshape scores.
- **Eye state:** EAR and blink blendshapes are fused; the optional eye SVM can add an image-based probability.
- **Blink tracking:** short closures are counted as blinks; prolonged closure raises the high-risk state and alarm.
- **Yawning:** mouth aspect ratio and jaw-open blendshape are tracked over time.
- **Head movement:** face transformation matrix estimates pitch and yaw; pitch changes are compared with the driver's calibrated baseline.
- **Personal baseline:** calibration uses only frames that pass an open-eye gate (EAR, blink score and optional eye-model confidence). Closed/blinking frames are excluded.
- **Risk intelligence:** interpretable evidence fusion combines current closure, PERCLOS, yawns, nodding and long-blink indicators. Dashboard explanations show contributing indicators.
- **Trend:** the one-minute trend is a simple linear projection of recent measurements. It is explicitly an estimate, not a validated future prediction.
- **Alarm:** browser-generated audible alarm starts on prolonged eye closure / high-risk conditions and stops after recovery. Browser audio permission is required.
- **History:** SQLite stores session statistics and events. Webcam images are not saved.

## 4. Dataset included

The supplied original archive is included unchanged at `dataset/archive.zip`.

| Class | Images |
|---|---:|
| Closed | 726 |
| Open | 726 |
| no_yawn | 725 |
| yawn | 723 |
| **Total** | **2,900** |

The `Closed` and `Open` folders contain individual eye images; `no_yawn` and `yawn` contain face images. They are image samples, not timestamped video sequences. They can support image-level classification, but **cannot train or validate a temporal sequence model by themselves**.

### Validate dataset folder structure

```bash
python training/prepare_dataset.py
```

### Train optional live eye classifier

```bash
pip install -r requirements-training.txt
python training/train_eye_model.py
```

This uses only the `Open` and `Closed` eye-image folders. It saves `models/eye_model.joblib`. Restart the application to load it.

### Train an offline four-class image baseline

```bash
python training/train_image_classifier.py
```

This trains a separate four-class image classifier and reports held-out metrics. It saves `models/four_class_image_classifier.joblib`. This offline model is **not** used as a temporal predictor and is not wired into webcam risk scoring.

Training is optional; the webcam system runs with MediaPipe landmarks and the temporal rule-based risk engine even when no optional classifier has been trained.

## 5. Tests

With project dependencies installed:

```bash
python -m unittest discover -s tests -v
```

For the camera-free fatigue-engine tests only:

```bash
python -m unittest discover -s tests -p "test_fatigue_engine.py" -v
```

The tests use synthetic measurements and a fake analyzer. They check risk logic, calibration gating, alarms, recovery, database/API flows and report generation. They do **not** prove that a particular laptop camera works; verify that on the target Windows laptop.

## 6. Project structure

- `main.py` — startup, dependency checks, model download and browser launch
- `run.bat` — Windows one-click startup
- `config.py` — settings and thresholds
- `detection/` — face, eye, head-pose, yawn and fatigue logic
- `backend/` — Flask API, session monitoring, SQLite and reports
- `frontend/` — responsive dashboard, live monitoring, charts and history
- `training/` — dataset inspection, preprocessing, training and evaluation
- `dataset/archive.zip` — original 2,900-image dataset
- `tests/` — automated unit/API tests
- `models/` — downloaded MediaPipe task file and optional trained models
- `database/` — local session database
- `outputs/logs/` — application log

## 7. Research limitations to report honestly

1. The current temporal system is a transparent rule/evidence-fusion engine, not a trained temporal neural network.
2. The displayed trend is a short linear extrapolation and has not been clinically or experimentally validated.
3. Dataset images do not include continuous sequence timestamps, so blink duration, PERCLOS over time, sleep episodes and temporal prediction must be assessed from separately recorded, labelled video sessions.
4. Head-pose and eye measurements depend on camera placement, lighting, glasses and face visibility.
5. Do not present accuracy claims for webcam drowsiness detection until you evaluate labelled recordings from representative participants and report false alarms and missed detections.

## 8. Privacy

Camera frames are processed locally by the Flask application and are not written to disk. The database stores numeric session measurements and event text only. The web server binds to `127.0.0.1` so it is not exposed to the local network by default.
