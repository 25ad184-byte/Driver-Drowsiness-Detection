"""DriveSafe AI - open this file in VS Code and click "Run Python File"."""
import importlib.util
import logging
import os
import socket
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

NEEDED = {"flask": "flask", "cv2": "opencv-contrib-python", "mediapipe": "mediapipe",
          "numpy": "numpy", "reportlab": "reportlab"}


def install_requirements():
    missing = [pkg for module, pkg in NEEDED.items() if importlib.util.find_spec(module) is None]
    if not missing:
        return
    print("First run: installing", ", ".join(missing), "(needs internet, takes a few minutes)")
    code = subprocess.call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
    if code != 0:
        sys.exit("\nInstall failed. Use Python 3.10, 3.11 or 3.12 (64-bit), check your "
                 "internet, then run main.py again.")
    importlib.invalidate_caches()


def download_model(path, url):
    if path.exists() and path.stat().st_size > 1_000_000:
        return True
    print("First run: downloading the face landmark model (about 4 MB)...")
    part = path.with_suffix(".part")
    try:
        path.parent.mkdir(exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            part.write_bytes(response.read())
        if part.stat().st_size <= 1_000_000:
            raise OSError("downloaded file is too small")
        part.replace(path)
        return True
    except Exception as exc:
        print(f"\nCould not download the model: {exc}\nDownload it in your browser from:\n  {url}"
              f"\nand save it as:\n  {path}\nThen run main.py again.\n")
        return False


def free_port(host, preferred):
    for port in range(preferred, preferred + 20):
        with socket.socket() as probe:
            if probe.connect_ex((host, port)) != 0:
                return port
    sys.exit("No free port found. Close other running copies and try again.")


def main():
    install_requirements()
    import config
    from backend.app import create_app

    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(config.LOG_DIR / "drivesafe.log", encoding="utf-8")])
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    analyzer = None
    if download_model(config.LANDMARKER_PATH, config.LANDMARKER_URL):
        try:
            from detection.face_detection import FaceAnalyzer
            analyzer = FaceAnalyzer(config.LANDMARKER_PATH, config.EYE_MODEL_PATH)
        except Exception:
            logging.exception("Could not load the face model. Delete %s and run again.",
                              config.LANDMARKER_PATH)

    app = create_app(analyzer)
    port = free_port(config.HOST, config.PORT)
    url = f"http://{config.HOST}:{port}"
    print(f"\nDriveSafe AI is running at {url}\nStop it with Ctrl+C or the stop button in VS Code.\n")
    if not os.environ.get("DRIVESAFE_NO_BROWSER"):
        threading.Timer(1.0, webbrowser.open, [url]).start()
    try:
        app.run(host=config.HOST, port=port, debug=False, threaded=True)
    finally:
        app.extensions["monitor"].stop()


if __name__ == "__main__":
    main()
