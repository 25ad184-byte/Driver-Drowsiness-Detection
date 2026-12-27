"""Validate the provided dataset archive without extracting 2,900 files."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from training.preprocessing import inspect_archive

def main(path="dataset/archive.zip"):
    counts, invalid = inspect_archive(path)
    print("Dataset:", path)
    for cls in ("Closed", "Open", "no_yawn", "yawn"):
        print(f"{cls:10s}: {counts.get(cls, 0)}")
    print("Total labelled images:", sum(counts.values()))
    print("Unlabelled images:", len(invalid))
    if sum(counts.values()) != 2900:
        print("WARNING: expected 2,900 labelled images; verify the archive.")
    else:
        print("Dataset structure check: PASS")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dataset/archive.zip")
