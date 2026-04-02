#!/usr/bin/env python3
"""
MATS Workshop registration server (Flask)
──────────────────────────────────────────
Local:   python3 server.py  →  http://localhost:8080
Render:  gunicorn server:app  (PORT set automatically by Render)

Environment variables (set in Render dashboard):
  EMAIL_FROM     sender address, e.g. mats-workshop@gmail.com
  EMAIL_TO       where registrations are forwarded, e.g. linda@misu.su.se
  EMAIL_PASS     app-password for the sender Gmail account
  (leave unset to disable email — registrations still saved to disk)
"""

import csv
import json
import os
import smtplib
import ssl
from datetime import datetime
from email.mime.text import MIMEText
from pathlib import Path
from flask import Flask, request, send_file

# ── Paths ─────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent
REG_DIR   = BASE_DIR / "registrations"
PRES_DIR  = BASE_DIR / "presentations"
CSV_FILE  = REG_DIR / "all_registrations.csv"

REG_DIR.mkdir(exist_ok=True)
PRES_DIR.mkdir(exist_ok=True)

CSV_FIELDS = [
    "timestamp", "first_name", "last_name",
    "diet", "diet_other", "meals",
]

# ── Flask app ─────────────────────────────────────────
app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")


# ── Serve the HTML page ───────────────────────────────
@app.route("/")
def index():
    return send_file(BASE_DIR / "mats_workshop.html")


# ── Handle registration form ──────────────────────────
@app.route("/register", methods=["POST"])
def register():
    first_name = request.form.get("first_name", "").strip()
    last_name  = request.form.get("last_name",  "").strip()

    if not first_name or not last_name:
        return "first_name and last_name are required", 400

    safe_first = "".join(c for c in first_name if c.isalnum() or c in "-_")
    safe_last  = "".join(c for c in last_name  if c.isalnum() or c in "-_")

    # Dietary checkboxes
    diet_items = request.form.getlist("diet")
    diet_str   = ", ".join(diet_items)

    # Meal attendance checkboxes
    meal_labels = {
        "lunch_mon":         "Lunch Mon 13 Apr",
        "lunch_tue":         "Lunch Tue 14 Apr",
        "lunch_wed":         "Lunch Wed 15 Apr",
        "lunch_thu":         "Lunch Thu 16 Apr",
        "welcome_reception": "Welcome reception (Mon eve)",
        "workshop_dinner":   "Workshop dinner (Wed eve)",
    }
    meal_items = request.form.getlist("meals")
    meals_str  = ", ".join(meal_labels.get(v, v) for v in meal_items)

    # ── Build record ──────────────────────────────────
    record = {
        "timestamp":  datetime.now().isoformat(timespec="seconds"),
        "first_name": first_name,
        "last_name":  last_name,
        "diet":       diet_str,
        "diet_other": request.form.get("diet_other", "").strip(),
        "meals":      meals_str,
    }

    # ── Save individual JSON ──────────────────────────
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = REG_DIR / f"{ts}_{safe_first}_{safe_last}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    # ── Append to master CSV ──────────────────────────
    write_header = not CSV_FILE.exists()
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerow(record)

    # ── Email notification ────────────────────────────
    _send_email(record)

    print(f"  [+] Registered: {first_name} {last_name}")
    return "OK", 200


def _send_email(record: dict):
    """Send a registration notification email. Silently skips if not configured."""
    email_from = os.environ.get("EMAIL_FROM", "")
    email_to   = os.environ.get("EMAIL_TO",   "")
    email_pass = os.environ.get("EMAIL_PASS",  "")
    if not (email_from and email_to and email_pass):
        return

    body = "\n".join(f"{k}: {v}" for k, v in record.items())
    msg  = MIMEText(f"New registration received:\n\n{body}", "plain", "utf-8")
    msg["Subject"] = (
        f"MATS Workshop registration — "
        f"{record['first_name']} {record['last_name']}"
    )
    msg["From"]    = email_from
    msg["To"]      = email_to

    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx) as smtp:
            smtp.login(email_from, email_pass)
            smtp.sendmail(email_from, email_to, msg.as_string())
        print(f"  [✉] Email sent to {email_to}")
    except Exception as e:
        print(f"  [!] Email failed: {e}")


# ── Download the master CSV ───────────────────────────
@app.route("/admin/registrations.csv")
def download_csv():
    """Simple admin download endpoint — protect with a secret path in production."""
    if CSV_FILE.exists():
        return send_file(CSV_FILE, as_attachment=True)
    return "No registrations yet.", 404


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"MATS Workshop server running at  http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
