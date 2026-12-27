"""Flask application: serves the website and the JSON API."""
import json
import logging
import re
import time

from flask import Flask, Response, abort, jsonify, render_template, request

import config
from . import reports
from .database import Database
from .monitor import Monitor


def create_app(analyzer, db_path=None):
    app = Flask(__name__, template_folder=str(config.ROOT / "frontend" / "templates"),
                static_folder=str(config.ROOT / "frontend" / "static"))
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    db = Database(db_path)
    monitor = Monitor(db)
    app.extensions["monitor"] = monitor

    def load_settings():
        values = dict(config.DEFAULT_SETTINGS)
        for row in db.query("SELECT key,value FROM settings"):
            if row["key"] in values:
                values[row["key"]] = json.loads(row["value"])
        return values

    @app.before_request
    def local_only():
        # blocks other websites from talking to this local server
        if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
            abort(403)
        if request.method not in ("GET", "HEAD") and request.headers.get("X-DriveSafe") != "1":
            abort(403)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/status")
    def status():
        return jsonify(model_loaded=analyzer is not None,
                       eye_model=getattr(analyzer, "eye_model", None) is not None,
                       monitoring=monitor.session is not None)

    @app.route("/api/settings", methods=["GET", "POST"])
    def settings():
        if request.method == "POST":
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                abort(400)
            try:
                clean = {}
                if "driver_id" in data:
                    clean["driver_id"] = re.sub(r"[^\w \-]", "", str(data["driver_id"]))[:32] or "DRIVER-01"
                if "camera_id" in data:
                    clean["camera_id"] = str(data["camera_id"])[:200]
                if data.get("sensitivity") in config.SENSITIVITY:
                    clean["sensitivity"] = data["sensitivity"]
                for key, low, high, cast in (("calibration_seconds", 3, 20, int),
                                             ("fps", 5, 15, int), ("volume", 0, 1, float)):
                    if key in data:
                        clean[key] = min(high, max(low, cast(data[key])))
                for key in ("sound_enabled", "yawn_sound"):
                    if key in data:
                        clean[key] = bool(data[key])
            except (TypeError, ValueError):
                abort(400)
            for key, value in clean.items():
                db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))
        return jsonify(load_settings())

    @app.post("/api/session/start")
    def start():
        if analyzer is None:
            return jsonify(error="The face model is not loaded. See the terminal window."), 503
        return jsonify(session_id=monitor.start(load_settings()))

    @app.post("/api/session/<int:sid>/stop")
    def stop(sid):
        monitor.stop(sid)
        return jsonify(ok=True)

    @app.post("/api/session/<int:sid>/frame")
    def frame(sid):
        if analyzer is None:
            abort(503)
        began = time.perf_counter()
        try:
            measurements = analyzer.analyze(request.get_data())
        except Exception:
            logging.exception("Frame analysis failed")
            return jsonify(error="Analysis failed. See the terminal window."), 500
        if measurements is None:
            abort(400)
        state = monitor.process(sid, measurements, 1000 * (time.perf_counter() - began))
        if state is None:
            return jsonify(error="This session has ended."), 409
        for key in ("box", "eyes", "mouth"):
            state[key] = measurements.get(key)
        return jsonify(state)

    def get_session(sid):
        rows = db.query("SELECT * FROM sessions WHERE id=?", (sid,))
        if not rows:
            abort(404)
        return rows[0]

    @app.get("/api/sessions")
    def sessions():
        return jsonify(db.query("SELECT * FROM sessions ORDER BY id DESC"))

    @app.get("/api/sessions/<int:sid>")
    def session_detail(sid):
        return jsonify(session=get_session(sid),
                       events=db.query("SELECT ts,event,severity FROM events WHERE session_id=? ORDER BY id", (sid,)),
                       samples=db.query("SELECT * FROM samples WHERE session_id=? ORDER BY ts", (sid,)))

    @app.delete("/api/sessions/<int:sid>")
    def delete_session(sid):
        if monitor.session and monitor.session.id == sid:
            abort(409)
        for table, column in (("sessions", "id"), ("events", "session_id"), ("samples", "session_id")):
            db.execute(f"DELETE FROM {table} WHERE {column}=?", (sid,))
        return jsonify(ok=True)

    @app.get("/api/events")
    def events():
        return jsonify(db.query("SELECT session_id,ts,event,severity FROM events ORDER BY id DESC LIMIT 200"))

    @app.get("/api/analytics")
    def analytics():
        daily = db.query(
            "SELECT date(start,'unixepoch','localtime') AS day, COUNT(*) AS sessions,"
            " SUM(duration) AS duration, SUM(alerts) AS alerts, SUM(yawns) AS yawns,"
            " SUM(avg_score*frames)/MAX(SUM(frames),1) AS avg_score,"
            " MAX(max_perclos) AS perclos FROM sessions GROUP BY day ORDER BY day DESC LIMIT 56")
        total = db.query(
            "SELECT COUNT(*) AS sessions, COALESCE(SUM(duration),0) AS duration,"
            " COALESCE(SUM(alerts),0) AS alerts, COALESCE(SUM(yawns),0) AS yawns,"
            " COALESCE(SUM(avg_score*frames)/MAX(SUM(frames),1),0) AS avg_score,"
            " COALESCE(SUM(face_pct*frames)/MAX(SUM(frames),1),0) AS face_pct,"
            " COALESCE(SUM(avg_ms*frames)/MAX(SUM(frames),1),0) AS avg_ms FROM sessions")[0]
        return jsonify(total=total, daily=daily[::-1])

    @app.get("/api/sessions/<int:sid>/report.<kind>")
    def report(sid, kind):
        s = get_session(sid)
        ev = db.query("SELECT * FROM events WHERE session_id=? ORDER BY id", (sid,))
        if kind == "csv":
            body = reports.to_csv(s, ev, db.query("SELECT * FROM samples WHERE session_id=? ORDER BY ts", (sid,)))
            mime = "text/csv"
        elif kind == "pdf":
            body, mime = reports.to_pdf(s, ev), "application/pdf"
        else:
            abort(404)
        return Response(body, mimetype=mime, headers={
            "Content-Disposition": f"attachment; filename=drivesafe_session_{sid}.{kind}"})

    return app
