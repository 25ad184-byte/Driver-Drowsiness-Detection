"""Run:  python -m unittest discover tests
Uses made-up measurements instead of a camera, so it needs no face model."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import create_app                       # noqa: E402
from detection.fatigue_analysis import FatigueEngine     # noqa: E402

OPEN = dict(face=True, ear=0.30, blink=0.05, mar=0.05, jaw_open=0.02, pitch=0.0, yaw=0.0,
            brightness=120)
SHUT = dict(OPEN, ear=0.08, blink=0.85)
YAWN = dict(OPEN, mar=0.8, jaw_open=0.8)
NONE = dict(face=False, brightness=120)


class Driver:
    def __init__(self):
        self.engine, self.t, self.events = FatigueEngine(), 0.0, []

    def run(self, frame, seconds):
        for _ in range(round(seconds * 10)):
            self.t += 0.1
            state = self.engine.update(self.t, frame)
            self.events += [e for e, _ in state["events"]]
        return state


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.d = Driver()
        self.d.run(OPEN, 8)

    def test_calibration_never_learns_from_closed_eye_frames(self):
        engine = FatigueEngine(calibration_seconds=3)
        for i in range(80):
            state = engine.update(i * 0.1, SHUT)
        self.assertFalse(state["calibrated"])
        self.assertEqual(engine._cal_ear, [])
        for i in range(1, 50):
            state = engine.update(8 + i * 0.1, OPEN)
        self.assertTrue(state["calibrated"])
        self.assertGreater(engine.base_ear, 0.22)

    def test_alert_driver_is_safe(self):
        s = self.d.run(OPEN, 60)
        self.assertEqual((s["status"], s["alarm"], s["eye_state"]), ("SAFE", False, "OPEN"))

    def test_blinking_raises_no_alert(self):
        for _ in range(20):
            self.d.run(SHUT, 0.2)
            s = self.d.run(OPEN, 3)
            self.assertFalse(s["alarm"])
        self.assertEqual(s["status"], "SAFE")
        self.assertEqual(s["total_blinks"], 20)

    def test_long_closure_alarms_then_recovers(self):
        self.d.run(OPEN, 30)
        self.assertFalse(self.d.run(SHUT, 1.0)["alarm"])
        s = self.d.run(SHUT, 1.0)
        self.assertEqual((s["status"], s["alarm"]), ("DROWSY", True))
        s = self.d.run(OPEN, 5)
        self.assertNotEqual(s["status"], "DROWSY")
        self.assertFalse(s["alarm"])
        self.assertEqual(self.d.events.count("Drowsiness detected"), 1)

    def test_yawns_are_counted_and_warn(self):
        for _ in range(2):
            self.d.run(YAWN, 2.5)
            s = self.d.run(OPEN, 3)
        self.assertEqual((s["yawns"], s["status"]), (2, "WARNING"))

    def test_talking_is_not_a_yawn(self):
        for _ in range(10):
            self.d.run(YAWN, 0.5)
            s = self.d.run(OPEN, 0.5)
        self.assertEqual(s["yawns"], 0)

    def test_head_drop(self):
        s = self.d.run(dict(OPEN, pitch=25), 3)
        self.assertEqual(s["status"], "WARNING")
        self.assertIn("Head dropped forward", self.d.events)

    def test_face_lost_while_eyes_shut_alarms(self):
        self.d.run(SHUT, 0.8)
        self.assertTrue(self.d.run(NONE, 2)["alarm"])

    def test_face_lost_normally_only_warns(self):
        s = self.d.run(NONE, 5)
        self.assertEqual((s["status"], s["alarm"]), ("WARNING", False))
        self.assertLess(s["confidence"], 0.7)

    def test_stalled_stream_is_not_eye_closure(self):
        self.d.run(SHUT, 0.3)
        self.d.t += 30
        self.assertFalse(self.d.run(SHUT, 0.3)["alarm"])


class FakeAnalyzer:
    frame = OPEN

    def analyze(self, data):
        return dict(self.frame) if data else None


class ApiTests(unittest.TestCase):
    H = {"X-DriveSafe": "1"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(FakeAnalyzer(), Path(self.tmp.name) / "t.db")
        self.c = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_session_and_reports(self):
        sid = self.c.post("/api/session/start", headers=self.H).get_json()["session_id"]
        for _ in range(3):
            r = self.c.post(f"/api/session/{sid}/frame", data=b"x", headers=self.H)
            self.assertEqual(r.status_code, 200)
        self.c.post(f"/api/session/{sid}/stop", headers=self.H)
        self.assertEqual(self.c.get("/api/sessions").get_json()[0]["frames"], 3)
        self.assertTrue(self.c.get(f"/api/sessions/{sid}/report.pdf").data.startswith(b"%PDF"))
        self.assertIn(b"DriveSafe", self.c.get(f"/api/sessions/{sid}/report.csv").data)
        self.assertEqual(self.c.get("/api/analytics").get_json()["total"]["sessions"], 1)
        r = self.c.post(f"/api/session/{sid}/frame", data=b"x", headers=self.H)
        self.assertEqual(r.status_code, 409)
        self.c.delete(f"/api/sessions/{sid}", headers=self.H)
        self.assertEqual(self.c.get("/api/sessions").get_json(), [])

    def test_other_websites_are_blocked(self):
        self.assertEqual(self.c.post("/api/session/start").status_code, 403)
        self.assertEqual(self.c.get("/api/sessions", headers={"Host": "evil.example"}).status_code, 403)

    def test_settings_are_validated(self):
        r = self.c.post("/api/settings", json={"fps": 999, "driver_id": "<b>x</b>"}, headers=self.H)
        self.assertEqual((r.get_json()["fps"], r.get_json()["driver_id"]), (15, "bxb"))
        r = self.c.post("/api/settings", json={"fps": "abc"}, headers=self.H)
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
