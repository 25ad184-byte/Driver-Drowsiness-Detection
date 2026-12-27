"""Shared metric printing: accuracy, precision, recall, F1, false and missed alarms."""


def report(title, truth, predicted):
    pairs = list(zip(truth, predicted))
    tp = sum(1 for t, p in pairs if t and p)
    tn = sum(1 for t, p in pairs if not t and not p)
    fp = sum(1 for t, p in pairs if not t and p)
    fn = sum(1 for t, p in pairs if t and not p)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    result = {
        "accuracy": (tp + tn) / max(len(pairs), 1),
        "precision": precision, "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "false_alarm_rate": fp / (fp + tn) if fp + tn else 0.0,
        "miss_rate": fn / (fn + tp) if fn + tp else 0.0,
    }
    print(f"\n{title} (n={len(pairs)})")
    for key, value in result.items():
        print(f"  {key:17s}{value:.3f}")
    return result
