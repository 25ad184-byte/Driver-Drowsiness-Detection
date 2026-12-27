"""Dataset readers for the supplied 4-class image archive.

Open/Closed folders contain eye crops; no_yawn/yawn contain face images.
These are independent image-classification tasks, not video sequences.
"""
import sys
import zipfile
from pathlib import Path, PurePosixPath
from collections import Counter

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detection.eye_detection import features  # noqa: E402

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".pgm"}
CLASS_NAMES = {"closed": "Closed", "open": "Open", "no_yawn": "no_yawn", "yawn": "yawn"}


def class_of(path):
    for part in reversed(path.parts[:-1]):
        name = part.lower().replace("-", "_").replace(" ", "_")
        if name in CLASS_NAMES:
            return CLASS_NAMES[name]
    return None


def label_of(path):
    """Binary eye label: 0=open, 1=closed. Yawn images are excluded."""
    cls = class_of(path)
    return 0 if cls == "Open" else 1 if cls == "Closed" else None


def inspect_archive(zip_path):
    counts, invalid = Counter(), []
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            path = PurePosixPath(name)
            if path.suffix.lower() not in IMAGE_TYPES:
                continue
            cls = class_of(path)
            if cls:
                counts[cls] += 1
            else:
                invalid.append(name)
    return dict(counts), invalid


def load(zip_path, limit_per_class=10000):
    """Load eye crops only for the optional live eye SVM. Returns X, y, groups."""
    x, y, groups, counts = [], [], [], {0: 0, 1: 0}
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if label_of(PurePosixPath(n)) is not None]
        np.random.default_rng(42).shuffle(names)
        for name in names:
            label = label_of(PurePosixPath(name))
            if counts[label] >= limit_per_class:
                continue
            image = cv2.imdecode(np.frombuffer(z.read(name), np.uint8), cv2.IMREAD_GRAYSCALE)
            if image is None:
                continue
            x.append(features(image))
            y.append(label)
            # No subject IDs are supplied, so each image is its own group.
            groups.append(name)
            counts[label] += 1
    return np.asarray(x), np.asarray(y), np.asarray(groups)


def load_four_class(zip_path, limit_per_class=10000, image_size=(64, 64)):
    """Load all four image classes for an offline baseline image classifier."""
    x, y = [], []
    mapping = {name: i for i, name in enumerate(("Closed", "Open", "no_yawn", "yawn"))}
    counts = Counter()
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if class_of(PurePosixPath(n))]
        np.random.default_rng(42).shuffle(names)
        for name in names:
            cls = class_of(PurePosixPath(name))
            if counts[cls] >= limit_per_class:
                continue
            image = cv2.imdecode(np.frombuffer(z.read(name), np.uint8), cv2.IMREAD_GRAYSCALE)
            if image is None:
                continue
            image = cv2.resize(image, image_size, interpolation=cv2.INTER_AREA)
            x.append(image.reshape(-1).astype(np.float32) / 255.0)
            y.append(mapping[cls])
            counts[cls] += 1
    return np.asarray(x), np.asarray(y), mapping
