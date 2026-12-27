"""Compare the fused score against single indicators on YOUR labelled sessions.

1. Record sessions in the app (the driver acts alert and drowsy at known times).
2. Make labels.csv with the seconds where the driver really was drowsy:
       session_id,start_s,end_s
       1,40,75
3. python training/evaluate_sessions.py labels.csv
Everything outside those ranges counts as alert.
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.database import Database  # noqa: E402
from evaluate_model import report      # noqa: E402

METHODS = {
    "Eye closure only (>= 1.0 s)": lambda s: s["closure"] >= 1.0,
    "PERCLOS only (>= 15 %)": lambda s: s["perclos"] >= 15,
    "Yawning only (>= 2 in 5 min)": lambda s: s["yawn_rate"] >= 2,
    "Temporal fusion (status DROWSY)": lambda s: s["status"] == "DROWSY",
}


def main(labels_path):
    ranges = {}
    with open(labels_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            ranges.setdefault(int(row["session_id"]), []).append(
                (float(row["start_s"]), float(row["end_s"])))
    db = Database()
    samples, truth = [], []
    for sid, spans in ranges.items():
        for s in db.query("SELECT * FROM samples WHERE session_id=? ORDER BY ts", (sid,)):
            samples.append(s)
            truth.append(any(a <= s["t"] <= b for a, b in spans))
    if not samples:
        sys.exit("No samples found for those session ids.")
    for name, rule in METHODS.items():
        report(name, truth, [rule(s) for s in samples])
        # detection latency: first positive after each labelled episode begins
        delays = []
        for sid, spans in ranges.items():
            for a, b in spans:
                hit = next((s["t"] - a for s in samples
                            if s["session_id"] == sid and a <= s["t"] <= b and rule(s)), None)
                delays.append(hit)
        found = [d for d in delays if d is not None]
        print(f"  episodes detected {len(found)}/{len(delays)}"
              + (f", mean delay {sum(found) / len(found):.1f} s" if found else ""))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
