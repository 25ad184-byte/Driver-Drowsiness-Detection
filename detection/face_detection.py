"""Finds the face with MediaPipe Face Landmarker and measures each frame."""
import threading
import time

import cv2
import mediapipe as mp
import numpy as np

from . import eye_detection, head_pose, yawn_detection


class FaceAnalyzer:
    def __init__(self, model_path, eye_model_path=None):
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                # read the bytes ourselves: folder paths with spaces or non-English
                # letters can break MediaPipe's own file loading on Windows
                model_asset_buffer=model_path.read_bytes()),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        self._lock = threading.Lock()
        self._last_ms = 0
        self.eye_model = eye_detection.load_eye_model(eye_model_path)

    def analyze(self, jpeg_bytes):
        """Return a dict of measurements for one frame, or None if it is not an image."""
        frame = cv2.imdecode(np.frombuffer(jpeg_bytes, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return None
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        result = {"face": False, "brightness": float(gray.mean())}

        image = mp.Image(image_format=mp.ImageFormat.SRGB,
                         data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        with self._lock:
            # VIDEO mode needs strictly increasing timestamps
            self._last_ms = max(self._last_ms + 1, int(time.monotonic() * 1000))
            found = self._landmarker.detect_for_video(image, self._last_ms)
        if not found.face_landmarks:
            return result

        points = np.array([(p.x * w, p.y * h) for p in found.face_landmarks[0]])
        shapes = {c.category_name: c.score for c in found.face_blendshapes[0]} \
            if found.face_blendshapes else {}
        pitch = yaw = 0.0
        if found.facial_transformation_matrixes:
            pitch, yaw = head_pose.angles(found.facial_transformation_matrixes[0])

        lo, hi = points.min(axis=0), points.max(axis=0)
        norm = lambda idx: [[round(float(points[i][0] / w), 4),
                             round(float(points[i][1] / h), 4)] for i in idx]
        result.update(
            face=True,
            ear=eye_detection.eye_aspect_ratio(points),
            blink=(shapes.get("eyeBlinkLeft", 0.0) + shapes.get("eyeBlinkRight", 0.0)) / 2,
            mar=yawn_detection.mouth_aspect_ratio(points),
            jaw_open=shapes.get("jawOpen", 0.0),
            pitch=pitch,
            yaw=yaw,
            model_closed=eye_detection.model_closed_probability(self.eye_model, gray, points),
            box=[float(lo[0] / w), float(lo[1] / h),
                 float((hi[0] - lo[0]) / w), float((hi[1] - lo[1]) / h)],
            eyes=[norm(eye_detection.RIGHT_EYE), norm(eye_detection.LEFT_EYE)],
            mouth=norm(yawn_detection.MOUTH_OUTLINE),
        )
        return result
