"""Eye measurements: Eye Aspect Ratio (EAR) and the optional trained eye model."""
import logging

import cv2
import numpy as np

# MediaPipe landmark numbers: corner, top, top, corner, bottom, bottom
RIGHT_EYE = [33, 160, 158, 133, 153, 144]
LEFT_EYE = [362, 385, 387, 263, 373, 380]
CROP_SIZE = (48, 48)


def _ear(p):
    width = np.linalg.norm(p[0] - p[3])
    if width < 1e-6:
        return 0.0
    return float((np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4])) / (2 * width))


def eye_aspect_ratio(points):
    return (_ear(points[RIGHT_EYE]) + _ear(points[LEFT_EYE])) / 2


def crop_eye(gray, points, indices):
    p = points[indices]
    cx, cy = p.mean(axis=0)
    half = max(np.ptp(p[:, 0]), 8) * 0.8
    x0, x1 = int(max(cx - half, 0)), int(min(cx + half, gray.shape[1]))
    y0, y1 = int(max(cy - half, 0)), int(min(cy + half, gray.shape[0]))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return gray[y0:y1, x0:x1]


def features(eye_gray):
    """Feature vector used both for training and for live prediction."""
    img = cv2.equalizeHist(cv2.resize(eye_gray, CROP_SIZE))
    hog = cv2.HOGDescriptor(CROP_SIZE, (16, 16), (8, 8), (8, 8), 9) \
        if hasattr(cv2, "HOGDescriptor") else None
    small = cv2.resize(img, (24, 24)).astype(np.float32).ravel() / 255.0
    if hog is None:   # some OpenCV 5 builds drop HOG
        gx = cv2.Sobel(img, cv2.CV_32F, 1, 0)
        gy = cv2.Sobel(img, cv2.CV_32F, 0, 1)
        grad = cv2.resize(cv2.magnitude(gx, gy), (24, 24)).ravel() / 1020.0
        return np.concatenate([small, grad])
    return np.concatenate([small, hog.compute(img).ravel()])


def load_eye_model(path):
    if not path or not path.exists():
        return None
    try:
        import joblib
        return joblib.load(path)   # only load model files you trained yourself
    except Exception as exc:
        logging.warning("Eye model ignored (%s). Retrain it with training/train_eye_model.py", exc)
        return None


def model_closed_probability(model, gray, points):
    if model is None:
        return None
    crops = [crop_eye(gray, points, idx) for idx in (RIGHT_EYE, LEFT_EYE)]
    vectors = [features(c) for c in crops if c is not None]
    if not vectors:
        return None
    column = list(model.classes_).index(1)     # 1 = closed
    return float(model.predict_proba(np.array(vectors))[:, column].mean())
