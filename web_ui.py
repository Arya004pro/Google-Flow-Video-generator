import logging
import threading
from datetime import datetime

from flask import Flask, redirect, render_template_string, request, url_for

from main import run_automation


app = Flask(__name__)

STATE = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "start_row": 1,
    "end_row": None,
    "result": None,
    "error": None,
    "logs": [],
}


def _append_log(msg: str):
    timestamp = datetime.now().strftime("%H:%M:%S")
    STATE["logs"].append(f"[{timestamp}] {msg}")
    STATE["logs"] = STATE["logs"][-400:]


class UILogHandler(logging.Handler):
    def emit(self, record):
        _append_log(self.format(record))


UI_HANDLER = UILogHandler()
UI_HANDLER.setLevel(logging.INFO)
UI_HANDLER.setFormatter(logging.Formatter("%(name)s: %(message)s"))


def _run_job(start_row: int, end_row: int | None):
    STATE["running"] = True
    STATE["started_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    STATE["finished_at"] = None
    STATE["result"] = None
    STATE["error"] = None
    STATE["logs"] = []
    STATE["start_row"] = start_row
    STATE["end_row"] = end_row

    root_logger = logging.getLogger()
    root_logger.addHandler(UI_HANDLER)

    _append_log(f"Starting automation for rows {start_row} to {end_row or 'end'}")
    try:
        result = run_automation(start_row=start_row, end_row=end_row)
        STATE["result"] = result
        _append_log("Automation finished.")
    except Exception as exc:
        STATE["error"] = str(exc)
        _append_log(f"Automation failed: {exc}")
    finally:
        STATE["running"] = False
        STATE["finished_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            root_logger.removeHandler(UI_HANDLER)
        except Exception:
            pass


@app.get("/")
def index():
    html = """
    <!doctype html>
    <html>
      <head>
        <meta charset="utf-8" />
        <meta http-equiv="refresh" content="5" />
        <title>Video Generator Automation</title>
        <style>
          body { font-family: Segoe UI, Arial, sans-serif; margin: 24px; background: #0f1115; color: #eceff4; }
          .card { background: #171a21; border: 1px solid #2b3242; border-radius: 10px; padding: 16px; margin-bottom: 16px; }
          input { padding: 8px; border-radius: 6px; border: 1px solid #3d4457; background: #0f1115; color: #eceff4; width: 120px; }
          button { padding: 9px 14px; border-radius: 8px; border: 0; background: #3a86ff; color: white; cursor: pointer; }
          .muted { color: #a8b2c3; }
          pre { white-space: pre-wrap; max-height: 420px; overflow: auto; background: #0f1115; border: 1px solid #2b3242; border-radius: 8px; padding: 10px; }
          .ok { color: #58d68d; }
          .err { color: #ff6b6b; }
        </style>
      </head>
      <body>
        <h2>Google Flow Video Automation</h2>
        <div class="card">
          <form method="post" action="/start">
            <label>Start Row:</label>
            <input type="number" name="start_row" min="1" value="{{ start_row }}" required />
            <label style="margin-left: 10px;">End Row (optional):</label>
            <input type="number" name="end_row" min="1" value="{{ end_row or '' }}" />
            <button type="submit" {% if running %}disabled{% endif %}>Start Automation</button>
          </form>
          <p class="muted">Auto-refresh every 5s. Open Brave debug profile and stay logged in.</p>
        </div>

        <div class="card">
          <div>Status:
            {% if running %}<span class="ok">Running</span>{% else %}<span>Idle</span>{% endif %}
          </div>
          <div class="muted">Started: {{ started_at or '-' }} | Finished: {{ finished_at or '-' }}</div>
          {% if error %}<div class="err">Error: {{ error }}</div>{% endif %}
          {% if result %}
            <div class="ok">Success rows: {{ result.get('success', [])|length }}</div>
            <div>Failed rows: {{ result.get('failed', [])|length }}</div>
          {% endif %}
        </div>

        <div class="card">
          <h4>Live Logs</h4>
          <pre>{% for line in logs %}{{ line }}\n{% endfor %}</pre>
        </div>
      </body>
    </html>
    """
    return render_template_string(html, **STATE)


@app.post("/start")
def start():
    if STATE["running"]:
        return redirect(url_for("index"))

    start_row = int(request.form.get("start_row", "1") or "1")
    end_raw = (request.form.get("end_row") or "").strip()
    end_row = int(end_raw) if end_raw else None

    t = threading.Thread(target=_run_job, args=(start_row, end_row), daemon=True)
    t.start()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
