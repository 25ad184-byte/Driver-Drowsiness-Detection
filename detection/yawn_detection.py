"""Mouth opening measurements and yawn counting."""
from collections import deque

import numpy as np

import config

TOP, BOTTOM, LEFT, RIGHT = 13, 14, 78, 308
MOUTH_OUTLINE = [61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91]


def mouth_aspect_ratio(points):
    width = np.linalg.norm(points[LEFT] - points[RIGHT])
    return float(np.linalg.norm(points[TOP] - points[BOTTOM]) / width) if width > 1e-6 else 0.0


class YawnTracker:
    def __init__(self):
        self.open_for = 0.0
        self.counted = False
        self.times = deque()
        self.total = 0

    def update(self, t, dt, mar, jaw_open):
        """Return True on the frame where a new yawn is confirmed."""
        while self.times and t - self.times[0] > config.YAWN_WINDOW:
            self.times.popleft()
        wide = mar is not None and (mar > 0.55 or (jaw_open > 0.6 and mar > 0.4))
        if not wide:
            self.open_for, self.counted = 0.0, False
            return False
        self.open_for += dt
        # talking opens the mouth briefly; a yawn stays open
        if self.open_for >= config.YAWN_MIN_SECONDS and not self.counted:
            self.counted = True
            self.total += 1
            self.times.append(t)
            return True
        return False
