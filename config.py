"""All paths and tunable numbers live here."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS_DIR = ROOT / "models"
LANDMARKER_PATH = MODELS_DIR / "face_landmarker.task"
LANDMARKER_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
                  "face_landmarker/float16/1/face_landmarker.task")
EYE_MODEL_PATH = MODELS_DIR / "eye_model.joblib"   # optional, made by training/
DB_PATH = ROOT / "database" / "drivesafe.db"
LOG_DIR = ROOT / "outputs" / "logs"

HOST = "127.0.0.1"   # local only: camera frames never leave this computer
PORT = 5000

# Settings the user can change on the Settings page
DEFAULT_SETTINGS = {
    "driver_id": "DRIVER-01",
    "camera_id": "",
    "sensitivity": "medium",      # low | medium | high
    "calibration_seconds": 5,
    "fps": 10,
    "volume": 0.7,
    "sound_enabled": True,
    "yawn_sound": True,
}

# closed_threshold: how closed an eye must look (0-1)
# drowsy_closure:   seconds of closed eyes that raises the alarm
SENSITIVITY = {
    "low":    {"closed_threshold": 0.58, "drowsy_closure": 2.0, "warn_score": 40, "drowsy_score": 75},
    "medium": {"closed_threshold": 0.50, "drowsy_closure": 1.5, "warn_score": 35, "drowsy_score": 70},
    "high":   {"closed_threshold": 0.45, "drowsy_closure": 1.1, "warn_score": 30, "drowsy_score": 62},
}

# Temporal fusion
PERCLOS_WINDOW = 60.0      # seconds
PERCLOS_MIN_DATA = 30.0    # seconds of data needed for full trust in PERCLOS
YAWN_WINDOW = 300.0
YAWN_MIN_SECONDS = 1.5
BLINK_WINDOW = 60.0
NOD_PITCH_DEG = 15.0       # head this far below the driver's own baseline
MAX_FRAME_GAP = 1.0        # longer gaps are not counted as eye closure
WEIGHTS = {"closure": 0.90, "perclos": 0.75, "yawn": 0.45, "nod": 0.50, "blink": 0.30}
