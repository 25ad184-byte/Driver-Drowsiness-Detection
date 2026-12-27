"""Train an offline 4-class image classifier from dataset/archive.zip.

This is an image-level baseline (Closed/Open eye crops and no_yawn/yawn face images).
It is NOT a temporal model and is NOT used as a substitute for live landmark tracking.
Run: python training/train_image_classifier.py
"""
import sys
from pathlib import Path

import joblib
from sklearn.decomposition import PCA
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from training.preprocessing import load_four_class, inspect_archive

def main(zip_path="dataset/archive.zip"):
    counts, invalid = inspect_archive(zip_path)
    print("Dataset class counts:", counts)
    if invalid:
        print("Unlabelled image files:", len(invalid))
    x, y, mapping = load_four_class(zip_path)
    if len(set(y.tolist())) != 4:
        raise SystemExit("Expected all four classes: Closed, Open, no_yawn and yawn.")
    # Split indices while preserving the four class proportions.\n    indices = list(range(len(y)))
    train_idx, test_idx = train_test_split(indices, test_size=0.2, random_state=42, stratify=y)
    n_components = min(100, len(train_idx) - 1, x.shape[1])
    model = make_pipeline(StandardScaler(), PCA(n_components=n_components, random_state=42),
                          SVC(C=3, kernel="rbf", class_weight="balanced"))
    model.fit(x[train_idx], y[train_idx])
    pred = model.predict(x[test_idx])
    names = [name for name, _ in sorted(mapping.items(), key=lambda item: item[1])]
    print("Held-out accuracy:", round(accuracy_score(y[test_idx], pred), 4))
    print(classification_report(y[test_idx], pred, target_names=names, zero_division=0))
    print("Confusion matrix (rows=true, columns=predicted):")
    print(confusion_matrix(y[test_idx], pred))
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    out = config.MODELS_DIR / "four_class_image_classifier.joblib"
    joblib.dump({"model": model, "class_names": names}, out)
    print("Saved:", out)
    print("This model classifies individual images only; it does not predict fatigue over time.")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dataset/archive.zip")
