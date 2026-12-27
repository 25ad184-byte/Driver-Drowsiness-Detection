"""Train the optional open/closed eye classifier from your dataset.
    pip install -r requirements-training.txt
    python training/train_eye_model.py dataset/archive.zip
The zip needs folders named like Open/Closed (or Open_Eyes/Closed_Eyes) containing
cropped eye images.
"""
import sys

import joblib
from sklearn.decomposition import PCA
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from preprocessing import load
from evaluate_model import report

import config  # path added by preprocessing


def main(zip_path):
    x, y, groups = load(zip_path)
    if len(y) < 50 or len(set(y.tolist())) < 2:
        sys.exit("Need both open and closed eye images. Run inspect_dataset.py to check "
                 "the folder names, then edit OPEN_NAMES / CLOSED_NAMES in preprocessing.py.")
    print(f"{len(y)} images: {(y == 0).sum()} open, {(y == 1).sum()} closed")
    train, test = next(GroupShuffleSplit(1, test_size=0.2, random_state=42).split(x, y, groups))
    model = make_pipeline(StandardScaler(), PCA(min(100, len(train) - 1, x.shape[1])),
                          SVC(probability=True, class_weight="balanced"))
    model.fit(x[train], y[train])
    report("Held-out test set", y[test], model.predict(x[test]))
    config.MODELS_DIR.mkdir(exist_ok=True)
    joblib.dump(model, config.EYE_MODEL_PATH)
    print("Saved", config.EYE_MODEL_PATH, "- restart main.py to use it.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dataset/archive.zip")
