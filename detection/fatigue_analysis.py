"""Personalised, uncertainty-aware temporal fatigue analysis.

Takes one measurement dict per frame plus its time, and returns the driver's state.
It has no camera or web code, so it can be unit tested and evaluated on its own.
"""
from collections import deque

import numpy as np

import config
from .risk_prediction import Forecaster, fuse
from .yawn_detection import YawnTracker


def clamp(x):
    return max(0.0, min(1.0, x))


class FatigueEngine:
    def __init__(self, sensitivity="medium", calibration_seconds=5):
        self.p = config.SENSITIVITY.get(sensitivity, config.SENSITIVITY["medium"])
        self.calibration_seconds = calibration_seconds
        self.base_ear, self.base_pitch = 0.28, 0.0
        self.calibrated = False
        self._cal_ear, self._cal_pitch, self._cal_time = [], [], 0.0
        self.last_t = None
        self.closure = 0.0
        self.longest_closure = 0.0
        self.nod = 0.0
        self.no_face = 0.0
        self.window = deque()      # (t, dt, closed)
        self.seen = deque()        # (t, face visible)
        self.blinks = deque()      # (t, duration)
        self.total_blinks = 0
        self.yawns = YawnTracker()
        self.forecaster = Forecaster()
        self.status = "SAFE"
        self._calm = 0.0
        self._alarm_until = 0.0
        self._next_repeat = 0.0
        self._last_low_light = -1e9
        self._no_face_reported = False
        self._nod_reported = False
        self._risk_at_loss = False

    def update(self, t, m):
        dt = 0.0 if self.last_t is None else max(0.0, t - self.last_t)
        if dt > config.MAX_FRAME_GAP:      # stream stalled: we saw nothing, assume nothing
            self.closure = self.nod = self.no_face = self.yawns.open_for = 0.0
            dt = 0.0
        self.last_t = t
        events = []
        face = m.get("face", False)
        dark = m.get("brightness", 128) < 50
        yaw_off = face and abs(m.get("yaw", 0)) > 35
        eyes_usable = face and not yaw_off
        eye_state, head_drop, closed = "UNKNOWN", 0.0, False

        self.seen.append((t, face))
        while self.seen and t - self.seen[0][0] > 10:
            self.seen.popleft()

        if face:
            self.no_face, self._no_face_reported = 0.0, False
            if not yaw_off:
                self._calibrate(dt, m)
            head_drop = m["pitch"] - self.base_pitch
        else:
            if self.no_face == 0.0:   # were eyes shut or head dropping as the face vanished?
                self._risk_at_loss = self.closure >= 0.5 or self.nod >= 0.5
            self.no_face += dt
            if self.no_face >= 3 and not self._no_face_reported:
                self._no_face_reported = True
                events.append(("Face not visible", "Warning"))

        if dark and t - self._last_low_light > 60:
            self._last_low_light = t
            events.append(("Low light: detection is less reliable", "Low"))

        # --- eyes ---------------------------------------------------------
        if eyes_usable:
            closed_value = self._closedness(m)
            closed = closed_value > self.p["closed_threshold"]
            eye_state = "CLOSED" if closed else "OPEN"
            if closed:
                self.closure += dt
                self.longest_closure = max(self.longest_closure, self.closure)
            else:
                if 0.05 <= self.closure <= 0.8:
                    self.blinks.append((t, self.closure))
                    self.total_blinks += 1
                self.closure = 0.0
            self.window.append((t, dt, closed))
        else:
            self.closure = 0.0
        while self.window and t - self.window[0][0] > config.PERCLOS_WINDOW:
            self.window.popleft()
        while self.blinks and t - self.blinks[0][0] > config.BLINK_WINDOW:
            self.blinks.popleft()

        # --- yawning and head ----------------------------------------------
        if self.yawns.update(t, dt, m.get("mar") if eyes_usable else None, m.get("jaw_open", 0)):
            events.append(("Yawning detected", "Low"))
        if face and self.calibrated and head_drop > config.NOD_PITCH_DEG:
            self.nod += dt
            if self.nod >= 2 and not self._nod_reported:
                self._nod_reported = True
                events.append(("Head dropped forward", "Warning"))
        else:
            self.nod, self._nod_reported = 0.0, False

        # --- fusion ----------------------------------------------------------
        valid = sum(d for _, d, _ in self.window)
        perclos = sum(d for _, d, c in self.window if c) / valid if valid else 0.0
        durations = [d for _, d in self.blinks]
        evidence = {
            "closure": clamp((self.closure - 0.4) / (self.p["drowsy_closure"] - 0.4)),
            "perclos": clamp((perclos - 0.08) / 0.22),
            "yawn": clamp(len(self.yawns.times) / 3),
            "nod": clamp(self.nod / 3),
            "blink": clamp((np.mean(durations) - 0.2) / 0.3) if len(durations) >= 5 else 0.0,
        }
        face_ratio = sum(1 for _, f in self.seen if f) / len(self.seen)
        light = 0.6 if dark else 1.0
        pose = 0.4 if yaw_off else 1.0
        confidence = face_ratio * light * pose
        data_trust = clamp(valid / config.PERCLOS_MIN_DATA)
        reliability = {"perclos": data_trust * light, "blink": data_trust * light,
                       "yawn": light, "nod": pose}
        score = fuse(evidence, reliability)
        slow = fuse({k: evidence[k] for k in ("perclos", "yawn", "blink")}, reliability)
        forecast = self.forecaster.update(t, slow, self.p["drowsy_score"])

        previous = self.status
        self._set_status(dt, score, evidence, eyes_usable and not closed)
        if self.status != previous:
            if self.status == "DROWSY":
                events.append(("Drowsiness detected", "Critical"))
            elif self.status == "WARNING" and previous == "SAFE":
                events.append(("Fatigue indicators increasing", "Warning"))

        return {
            "face": face, "eye_state": eye_state, "status": self.status,
            "risk": {"SAFE": "LOW", "WARNING": "MEDIUM", "DROWSY": "HIGH"}[self.status],
            "score": round(score, 1), "confidence": round(confidence, 2),
            "alarm": self._alarm(t, previous),
            "closure": round(self.closure, 2), "longest_closure": round(self.longest_closure, 2),
            "perclos": round(100 * perclos, 1), "blink_rate": len(self.blinks),
            "total_blinks": self.total_blinks, "yawns": self.yawns.total,
            "yawn_rate": len(self.yawns.times),
            "yawning": self.yawns.open_for >= 0.5,
            "pitch": round(head_drop, 1), "yaw": round(m.get("yaw", 0.0), 1),
            "low_light": dark, "calibrated": self.calibrated,
            "forecast": forecast,
            "evidence": {k: round(float(v), 2) for k, v in evidence.items()},
            "events": events,
        }

    def _calibrate(self, dt, m):
        """Learn only from stable, open-eye frames; closed/blinking frames never enter baseline."""
        if self.calibrated:
            return
        ear = float(m.get("ear", 0.0))
        blink = float(m.get("blink", 0.0))
        model_closed = m.get("model_closed")
        # Conservative warm-up gate prevents a sleepy/closed-eye start from becoming baseline.
        looks_open = ear >= 0.24 and blink < 0.30 and (model_closed is None or model_closed < 0.25)
        if not looks_open or dt <= 0:
            return
        self._cal_time += dt
        self._cal_ear.append(ear)
        self._cal_pitch.append(float(m.get("pitch", 0.0)))
        if self._cal_time >= self.calibration_seconds and len(self._cal_ear) >= 10:
            self.base_ear = float(np.clip(np.percentile(self._cal_ear, 60), 0.20, 0.42))
            self.base_pitch = float(np.median(self._cal_pitch))
            self.calibrated = True

    def _closedness(self, m):
        ratio = m["ear"] / self.base_ear
        value = 0.5 * clamp((1 - ratio) / 0.5) + 0.5 * m.get("blink", 0.0)
        if m.get("model_closed") is not None:
            value = 0.7 * value + 0.3 * m["model_closed"]
        return value

    def _set_status(self, dt, score, evidence, eyes_open):
        long_closure = self.closure >= self.p["drowsy_closure"]
        warn = (score >= self.p["warn_score"] or self.closure >= 0.8
                or len(self.yawns.times) >= 2 or self.nod >= 2
                or (self.no_face >= 3))
        if long_closure or score >= self.p["drowsy_score"]:
            self.status, self._calm = "DROWSY", 0.0
        elif self.status == "DROWSY":
            # need 3 calm seconds before stepping down
            self._calm = self._calm + dt if eyes_open and score < self.p["drowsy_score"] - 10 else 0.0
            if self._calm >= 3:
                self.status, self._calm = ("WARNING" if warn else "SAFE"), 0.0
        elif warn:
            self.status, self._calm = "WARNING", 0.0
        elif self.status == "WARNING":
            self._calm += dt
            if self._calm >= 2:
                self.status, self._calm = "SAFE", 0.0

    def _alarm(self, t, previous):
        # continuous while eyes stay shut, or the face vanished in a risky posture
        if self.closure >= self.p["drowsy_closure"]:
            return True
        if self._risk_at_loss and self.no_face >= 1.5:
            return True
        # otherwise sound for 3 s on becoming drowsy, then every 15 s while it persists
        if self.status == "DROWSY":
            if previous != "DROWSY" or t >= self._next_repeat:
                self._alarm_until, self._next_repeat = t + 3, t + 15
            return t < self._alarm_until
        return False
