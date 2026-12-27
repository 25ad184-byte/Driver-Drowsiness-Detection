"""Camera-free unit tests for temporal fatigue logic; no Flask or webcam needed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detection.fatigue_analysis import FatigueEngine

OPEN = dict(face=True, ear=0.30, blink=0.05, mar=0.05, jaw_open=0.02,
            pitch=0.0, yaw=0.0, brightness=120)
SHUT = dict(OPEN, ear=0.08, blink=0.85)
YAWN = dict(OPEN, mar=0.8, jaw_open=0.8)
NONE = dict(face=False, brightness=120)


class Driver:
    def __init__(self):
        self.engine, self.t = FatigueEngine(), 0.0

    def run(self, frame, seconds):
        state = None
        for _ in range(round(seconds * 10)):
            self.t += 0.1
            state = self.engine.update(self.t, frame)
        return state


class FatigueEngineTests(unittest.TestCase):
    def setUp(self):
        self.d = Driver()
        self.d.run(OPEN, 8)

    def test_closed_eye_frames_never_enter_calibration(self):
        engine = FatigueEngine()
        for i in range(80):
            state = engine.update(i * 0.1, SHUT)
        self.assertFalse(state["calibrated"])
        self.assertEqual(engine._cal_ear, [])

    def test_open_eye_frames_calibrate(self):
        self.assertTrue(self.d.engine.calibrated)

    def test_normal_open_eyes_remain_safe(self):
        state = self.d.run(OPEN, 60)
        self.assertEqual((state["status"], state["alarm"]), ("SAFE", False))

    def test_short_blinks_do_not_alarm(self):
        for _ in range(20):
            self.d.run(SHUT, 0.2)
            state = self.d.run(OPEN, 3)
            self.assertFalse(state["alarm"])
        self.assertEqual(state["total_blinks"], 20)

    def test_prolonged_eye_closure_alarms_and_recovers(self):
        self.d.run(OPEN, 30)
        self.assertFalse(self.d.run(SHUT, 1.0)["alarm"])
        state = self.d.run(SHUT, 1.0)
        self.assertEqual((state["status"], state["alarm"]), ("DROWSY", True))
        state = self.d.run(OPEN, 5)
        self.assertFalse(state["alarm"])
        self.assertNotEqual(state["status"], "DROWSY")

    def test_yawns_are_counted(self):
        for _ in range(2):
            self.d.run(YAWN, 2.5)
            state = self.d.run(OPEN, 3)
        self.assertEqual(state["yawns"], 2)

    def test_talking_is_not_counted_as_yawning(self):
        for _ in range(10):
            self.d.run(YAWN, 0.5)
            state = self.d.run(OPEN, 0.5)
        self.assertEqual(state["yawns"], 0)

    def test_head_drop_warns(self):
        state = self.d.run(dict(OPEN, pitch=25), 3)
        self.assertEqual(state["status"], "WARNING")

    def test_face_loss_after_eye_closure_alarms(self):
        self.d.run(SHUT, 0.8)
        state = self.d.run(NONE, 2)
        self.assertTrue(state["alarm"])

    def test_face_loss_without_prior_risk_does_not_alarm(self):
        state = self.d.run(NONE, 5)
        self.assertEqual((state["status"], state["alarm"]), ("WARNING", False))


if __name__ == "__main__":
    unittest.main()
