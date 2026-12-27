"""Evidence fusion and short-term fatigue forecasting."""
from collections import deque

import numpy as np

import config


def fuse(evidence, reliability):
    """Noisy-OR: each indicator can raise risk on its own, weak ones add up.
    reliability (0-1) lowers the influence of indicators we cannot trust right now."""
    remaining = 1.0
    for name, value in evidence.items():
        remaining *= 1.0 - config.WEIGHTS[name] * value * reliability.get(name, 1.0)
    return 100.0 * (1.0 - remaining)


class Forecaster:
    """Fits a straight line to the last minute of slow fatigue indicators."""

    def __init__(self):
        self.history = deque()

    def update(self, t, fatigue, limit):
        if not self.history or t - self.history[-1][0] >= 1.0:
            self.history.append((t, fatigue))
        while t - self.history[0][0] > 60:
            self.history.popleft()
        if len(self.history) < 20:
            return {"trend": "collecting data", "in_60s": None, "eta_seconds": None}
        xs, ys = np.array(self.history).T
        slope = float(np.polyfit(xs - xs[0], ys, 1)[0])
        trend = "rising" if slope > 0.15 else "falling" if slope < -0.15 else "stable"
        eta = None
        if trend == "rising" and fatigue < limit:
            eta = round((limit - fatigue) / slope)
        return {"trend": trend,
                "in_60s": round(float(np.clip(fatigue + slope * 60, 0, 100))),
                "eta_seconds": eta if eta is not None and eta <= 600 else None}
