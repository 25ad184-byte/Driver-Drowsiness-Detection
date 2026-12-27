"""Runs one live monitoring session and records it."""
import threading
import time

from detection.fatigue_analysis import FatigueEngine

LEVELS = {"SAFE": 0, "WARNING": 1, "DROWSY": 2}


class Session:
    def __init__(self, db, settings):
        self.db = db
        self.engine = FatigueEngine(settings["sensitivity"], settings["calibration_seconds"])
        self.started = time.time()
        self.id = db.execute("INSERT INTO sessions(driver_id,sensitivity,start) VALUES(?,?,?)",
                             (settings["driver_id"], settings["sensitivity"], self.started))
        self.frames = self.face_frames = self.alerts = self.warnings = 0
        self.score_sum = self.ms_sum = self.max_score = self.max_perclos = 0.0
        self.max_level = "SAFE"
        self._last_sample = self._last_save = 0.0

    def process(self, measurements, processing_ms, now=None):
        now = time.time() if now is None else now
        state = self.engine.update(now, measurements)
        self.frames += 1
        self.face_frames += state["face"]
        self.ms_sum += processing_ms
        self.score_sum += state["score"]
        self.max_score = max(self.max_score, state["score"])
        self.max_perclos = max(self.max_perclos, state["perclos"])
        if LEVELS[state["status"]] > LEVELS[self.max_level]:
            self.max_level = state["status"]
        for event, severity in state["events"]:
            self.alerts += severity == "Critical"
            self.warnings += severity == "Warning"
            self.db.execute("INSERT INTO events(session_id,ts,event,severity) VALUES(?,?,?,?)",
                            (self.id, now, event, severity))
        if now - self._last_sample >= 1:
            self._last_sample = now
            self.db.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (self.id, now, round(now - self.started, 1), state["score"],
                             state["closure"], state["perclos"], state["blink_rate"],
                             state["yawn_rate"], state["pitch"], state["confidence"],
                             state["status"]))
        if now - self._last_save >= 5:     # survive a crash or a closed tab
            self.save(now)
        state.update(alerts=self.alerts, duration=round(now - self.started),
                     processing_ms=round(processing_ms))
        state["events"] = [{"event": e, "severity": s, "ts": now} for e, s in state["events"]]
        return state

    def save(self, now=None):
        now = time.time() if now is None else now
        self._last_save = now
        n = max(self.frames, 1)
        self.db.execute(
            "UPDATE sessions SET end=?,duration=?,alerts=?,warnings=?,yawns=?,blinks=?,"
            "avg_score=?,max_score=?,max_level=?,max_perclos=?,longest_closure=?,frames=?,"
            "face_pct=?,avg_ms=? WHERE id=?",
            (now, now - self.started, self.alerts, self.warnings, self.engine.yawns.total,
             self.engine.total_blinks, self.score_sum / n, self.max_score, self.max_level,
             self.max_perclos, self.engine.longest_closure, self.frames,
             100 * self.face_frames / n, self.ms_sum / n, self.id))


class Monitor:
    def __init__(self, db):
        self.db = db
        self.session = None
        self.lock = threading.Lock()

    def start(self, settings):
        with self.lock:
            self._close()
            self.session = Session(self.db, settings)
            return self.session.id

    def process(self, session_id, measurements, processing_ms):
        with self.lock:
            if not self.session or self.session.id != session_id:
                return None
            return self.session.process(measurements, processing_ms)

    def stop(self, session_id=None):
        with self.lock:
            if self.session and session_id in (None, self.session.id):
                self._close()

    def _close(self):
        if not self.session:
            return
        # if the camera stopped sending long ago, end the session at the last frame
        last = self.session.engine.last_t
        now = time.time()
        self.session.save(last if last and now - last > 5 else now)
        self.session = None
