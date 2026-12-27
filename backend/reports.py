"""CSV and PDF session reports."""
import csv
import io
from datetime import datetime


def stamp(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else "-"


def clock(seconds):
    m, s = divmod(int(seconds or 0), 60)
    h, m = divmod(m, 60)
    return f"{h:02}:{m:02}:{s:02}"


def summary(s):
    return [
        ("Session", s["id"]), ("Driver ID", s["driver_id"]), ("Started", stamp(s["start"])),
        ("Ended", stamp(s["end"])), ("Duration", clock(s["duration"])),
        ("Sensitivity", s["sensitivity"]), ("Highest risk level", s["max_level"]),
        ("Drowsiness alerts", s["alerts"]), ("Warnings", s["warnings"]),
        ("Yawns", s["yawns"]), ("Blinks", s["blinks"]),
        ("Average risk score", round(s["avg_score"], 1)),
        ("Peak risk score", round(s["max_score"], 1)),
        ("Peak PERCLOS %", round(s["max_perclos"], 1)),
        ("Longest eye closure (s)", round(s["longest_closure"], 2)),
        ("Frames analysed", s["frames"]), ("Face visible %", round(s["face_pct"], 1)),
        ("Average processing time (ms)", round(s["avg_ms"], 1)),
    ]


def safe_cell(value):
    """Stop spreadsheet apps from running text as a formula."""
    text = str(value)
    return "'" + text if isinstance(value, str) and text[:1] in "=+-@" else text


def to_csv(session, events, samples):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["DriveSafe AI session report"])
    w.writerows([[k, safe_cell(v)] for k, v in summary(session)])
    w.writerow([])
    w.writerow(["Time", "Event", "Severity"])
    w.writerows([[stamp(e["ts"]), e["event"], e["severity"]] for e in events])
    w.writerow([])
    cols = ["t", "score", "closure", "perclos", "blink_rate", "yawn_rate", "pitch",
            "confidence", "status"]
    w.writerow(cols)
    w.writerows([[row[c] for c in cols] for row in samples])
    return out.getvalue().encode("utf-8-sig")


def to_pdf(session, events):
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                       ("FONTSIZE", (0, 0), (-1, -1), 9)])
    story = [Paragraph("DriveSafe AI - Session Report", styles["Title"]),
             Table([["Measure", "Value"]] + [[k, str(v)] for k, v in summary(session)],
                   colWidths=[200, 260], style=grid),
             Spacer(1, 16), Paragraph("Events", styles["Heading2"])]
    if events:
        story.append(Table([["Time", "Event", "Severity"]] +
                           [[stamp(e["ts"]), e["event"], e["severity"]] for e in events],
                           colWidths=[130, 250, 80], style=grid, repeatRows=1))
    else:
        story.append(Paragraph("No events were recorded.", styles["Normal"]))
    story += [Spacer(1, 16), Paragraph(escape(
        "Experimental driver-assistance prototype. It can miss drowsiness or raise false "
        "alarms and is not a replacement for safe driving practices."), styles["Italic"])]
    out = io.BytesIO()
    SimpleDocTemplate(out, title="DriveSafe AI report").build(story)
    return out.getvalue()
