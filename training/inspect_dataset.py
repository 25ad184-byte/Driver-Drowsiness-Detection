"""Show what is inside your dataset before choosing how to train.
    python training/inspect_dataset.py dataset/archive.zip
"""
import sys
import zipfile
from collections import Counter
from pathlib import PurePosixPath


def main(path):
    with zipfile.ZipFile(path) as z:
        files = [PurePosixPath(n) for n in z.namelist() if not n.endswith("/")]
    print(f"{len(files)} files in {path}\n\nFile types:")
    for ext, n in Counter(f.suffix.lower() or "(none)" for f in files).most_common():
        print(f"  {ext}: {n}")
    print("\nFolders (these are usually the class names):")
    for folder, n in sorted(Counter(str(f.parent) for f in files).items())[:40]:
        print(f"  {folder}: {n} files")
    print("\nExample files:")
    for f in files[:10]:
        print(" ", f)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dataset/archive.zip")
