import logging
import threading
import uuid
from datetime import datetime

from flask import Flask, jsonify, redirect, render_template_string, request, url_for

from automation_runner import run_automation


app = Flask(__name__)

# â”€â”€ Global state for web UI (single job) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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

# â”€â”€ Job registry for REST API (multiple jobs) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
JOBS = {}  # {job_id: {start_row, end_row, status, started_at, finished_at, result, error, logs, handler}}

JOB_LOCK = threading.Lock()


def _append_log(msg: str, job_id: str | None = None):
    """Append log to web UI state or to a specific job."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    formatted = f"[{timestamp}] {msg}"

    if job_id is None:
        # Web UI mode (legacy)
        STATE["logs"].append(formatted)
        STATE["logs"] = STATE["logs"][-400:]
    else:
        # API mode
        with JOB_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["logs"].append(formatted)
                JOBS[job_id]["logs"] = JOBS[job_id]["logs"][-400:]


class UILogHandler(logging.Handler):
    """Log handler for web UI (single job)."""

    def emit(self, record):
        _append_log(self.format(record))


class JobLogHandler(logging.Handler):
    """Log handler for REST API job tracking."""

    def __init__(self, job_id: str):
        super().__init__()
        self.job_id = job_id

    def emit(self, record):
        _append_log(self.format(record), job_id=self.job_id)


UI_HANDLER = UILogHandler()
UI_HANDLER.setLevel(logging.INFO)
UI_HANDLER.setFormatter(logging.Formatter("%(name)s: %(message)s"))


def _run_job(start_row: int, end_row: int | None, job_id: str | None = None):
    """Run automation for web UI (job_id=None) or REST API (job_id provided)."""
    if job_id is None:
        # Web UI mode
        STATE["running"] = True
        STATE["started_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        STATE["finished_at"] = None
        STATE["result"] = None
        STATE["error"] = None
        STATE["logs"] = []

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
    else:
        # API mode
        with JOB_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["status"] = "running"
                JOBS[job_id]["started_at"] = datetime.now().isoformat()
                JOBS[job_id]["logs"] = []

        root_logger = logging.getLogger()
        handler = JobLogHandler(job_id)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
        root_logger.addHandler(handler)

        _append_log(
            f"Starting automation for rows {start_row} to {end_row or 'end'}",
            job_id=job_id,
        )
        try:
            result = run_automation(start_row=start_row, end_row=end_row)
            with JOB_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["result"] = result
            _append_log("Automation finished.", job_id=job_id)
        except Exception as exc:
            error_msg = str(exc)
            with JOB_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["error"] = error_msg
            _append_log(f"Automation failed: {exc}", job_id=job_id)
        finally:
            with JOB_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["status"] = "completed"
                    JOBS[job_id]["finished_at"] = datetime.now().isoformat()
                    JOBS[job_id]["handler"] = handler
            try:
                root_logger.removeHandler(handler)
            except Exception:
                pass


@app.get("/")
def index():
    html = """
    <!doctype html>
    <html>
      <head>
        <meta charset="utf-8" />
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
          <p class="muted">No page refresh. Logs update automatically. Keep Brave debug profile open and logged in.</p>
        </div>

        <div class="card">
          <div>Status: <span id="status">Idle</span></div>
          <div class="muted">Started: <span id="started">-</span> | Finished: <span id="finished">-</span></div>
          <div id="error-box" style="display: none;"><span class="err" id="error-text"></span></div>
          <div id="result-box" style="display: none;">
            <div class="ok">Success rows: <span id="success-count">0</span></div>
            <div>Failed rows: <span id="failed-count">0</span></div>
          </div>
        </div>

        <div class="card">
          <h4>Live Logs</h4>
          <pre id="logs"></pre>
        </div>

        <script>
          function updateStatus() {
            fetch('/api/status')
              .then(r => r.json())
              .then(data => {
                // Update status
                let statusText = data.running ? 'Running' : 'Idle';
                if (data.running) statusText = '<span class="ok">' + statusText + '</span>';
                document.getElementById('status').innerHTML = statusText;
                
                // Update timestamps
                document.getElementById('started').innerText = data.started_at || '-';
                document.getElementById('finished').innerText = data.finished_at || '-';
                
                // Update error box
                if (data.error) {
                  document.getElementById('error-box').style.display = 'block';
                  document.getElementById('error-text').innerText = 'Error: ' + data.error;
                } else {
                  document.getElementById('error-box').style.display = 'none';
                }
                
                // Update result box
                if (data.result) {
                  document.getElementById('result-box').style.display = 'block';
                  let successCount = data.result.success ? data.result.success.length : 0;
                  let failedCount = data.result.failed ? data.result.failed.length : 0;
                  document.getElementById('success-count').innerText = successCount;
                  document.getElementById('failed-count').innerText = failedCount;
                } else {
                  document.getElementById('result-box').style.display = 'none';
                }
                
                // Update logs
                document.getElementById('logs').innerText = data.logs.join('\n');
              })
              .catch(err => console.log('Status update failed:', err));
          }
          
          // Update status on page load
          updateStatus();
          
          // Update every 5 seconds thereafter
          setInterval(updateStatus, 5000);
        </script>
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

    # Persist form values in STATE immediately so they don't reset
    STATE["start_row"] = start_row
    STATE["end_row"] = end_row

    t = threading.Thread(target=_run_job, args=(start_row, end_row), daemon=True)
    t.start()
    return redirect(url_for("index"))


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# REST API ENDPOINTS
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.get("/api/status")
def api_status():
    """Get current web UI status (for AJAX updates)."""
    return jsonify(
        {
            "running": STATE["running"],
            "started_at": STATE["started_at"],
            "finished_at": STATE["finished_at"],
            "error": STATE["error"],
            "result": STATE["result"],
            "logs": STATE["logs"],
        }
    ), 200


@app.post("/api/jobs")
def api_create_job():
    """
    Create a new job and start it.

    JSON Request body:
        {"start_row": 1, "end_row": 8}

    Response:
        {"job_id": "uuid", "status": "queued", "started_at": "..."}
    """
    data = request.get_json() or {}
    start_row = data.get("start_row", 1)
    end_row = data.get("end_row", None)

    # Validate
    if not isinstance(start_row, int) or start_row < 1:
        return jsonify({"error": "start_row must be an integer >= 1"}), 400
    if end_row is not None and (not isinstance(end_row, int) or end_row < start_row):
        return jsonify({"error": "end_row must be an integer >= start_row"}), 400

    # Create job
    job_id = str(uuid.uuid4())
    with JOB_LOCK:
        JOBS[job_id] = {
            "status": "queued",
            "start_row": start_row,
            "end_row": end_row,
            "started_at": None,
            "finished_at": None,
            "result": None,
            "error": None,
            "logs": [],
            "handler": None,
        }

    # Start job in background
    t = threading.Thread(
        target=_run_job, args=(start_row, end_row, job_id), daemon=True
    )
    t.start()

    return jsonify(
        {
            "job_id": job_id,
            "status": "queued",
            "start_row": start_row,
            "end_row": end_row,
        }
    ), 202


@app.get("/api/jobs/<job_id>")
def api_get_job(job_id: str):
    """
    Get job status and summary.

    Response:
        {
            "job_id": "uuid",
            "status": "running" | "completed",
            "start_row": 1,
            "end_row": 8,
            "started_at": "...",
            "finished_at": "..." or null,
            "result": {"success": [...], "failed": [...]},
            "error": null or error message,
        }
    """
    with JOB_LOCK:
        job = JOBS.get(job_id)

    if not job:
        return jsonify({"error": "Job not found"}), 404

    return jsonify(
        {
            "job_id": job_id,
            "status": job["status"],
            "start_row": job["start_row"],
            "end_row": job["end_row"],
            "started_at": job["started_at"],
            "finished_at": job["finished_at"],
            "result": job["result"],
            "error": job["error"],
        }
    ), 200


@app.get("/api/jobs/<job_id>/logs")
def api_get_job_logs(job_id: str):
    """
    Get live logs for a job.

    Response:
        {
            "job_id": "uuid",
            "logs": ["line1", "line2", ...]
        }
    """
    with JOB_LOCK:
        job = JOBS.get(job_id)

    if not job:
        return jsonify({"error": "Job not found"}), 404

    return jsonify(
        {
            "job_id": job_id,
            "logs": job["logs"],
        }
    ), 200


@app.get("/api/jobs")
def api_list_jobs():
    """
    List all jobs (recent first).

    Response:
        [
            {"job_id": "uuid", "status": "completed", "started_at": "...", ...},
            ...
        ]
    """
    with JOB_LOCK:
        jobs_list = [
            {
                "job_id": job_id,
                "status": job["status"],
                "start_row": job["start_row"],
                "end_row": job["end_row"],
                "started_at": job["started_at"],
                "finished_at": job["finished_at"],
            }
            for job_id, job in reversed(list(JOBS.items()))
        ]

    return jsonify(jobs_list), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)

