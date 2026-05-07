from flask import Flask, jsonify, redirect, render_template_string, request, url_for

from job_service import (
    create_api_job,
    get_api_job,
    get_api_job_logs,
    get_ui_state,
    list_api_jobs,
    start_ui_job,
)
from logging_setup import configure_logging

configure_logging()

app = Flask(__name__)
UI_BUILD = "2026-05-07.2"

DASHBOARD_HTML = """
<!doctype html>
<html>
  <head>
    <meta charset=\"utf-8\" />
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
    <p class="muted">UI build: {{ ui_build }}</p>
    <div class=\"card\">
      <form method=\"post\" action=\"/start\">
        <label>Start Row:</label>
        <input type=\"number\" name=\"start_row\" min=\"1\" value=\"{{ start_row }}\" required />
        <label style=\"margin-left: 10px;\">End Row (optional):</label>
        <input type=\"number\" name=\"end_row\" min=\"1\" value=\"{{ end_row or '' }}\" />
        <button type=\"submit\" {% if running %}disabled{% endif %}>Start Automation</button>
      </form>
      <p class=\"muted\">No page refresh. Logs update automatically. Keep Brave debug profile open and logged in.</p>
    </div>

    <div class=\"card\">
      <div>Status: <span id=\"status\">Idle</span></div>
      <div class=\"muted\">Started: <span id=\"started\">-</span> | Finished: <span id=\"finished\">-</span></div>
      <div id=\"error-box\" style=\"display: none;\"><span class=\"err\" id=\"error-text\"></span></div>
      <div id=\"result-box\" style=\"display: none;\">
        <div class=\"ok\">Success rows: <span id=\"success-count\">0</span></div>
        <div>Failed rows: <span id=\"failed-count\">0</span></div>
      </div>
    </div>

    <div class=\"card\">
      <h4>Live Logs</h4>
      <pre id=\"logs\">{{ '\\n'.join(logs) }}</pre>
    </div>

    <script>
      function updateStatus() {
        fetch('/api/status')
          .then(r => r.json())
          .then(data => {
            let statusText = data.running ? 'Running' : 'Idle';
            if (data.running) statusText = '<span class="ok">' + statusText + '</span>';
            document.getElementById('status').innerHTML = statusText;

            document.getElementById('started').innerText = data.started_at || '-';
            document.getElementById('finished').innerText = data.finished_at || '-';

            if (data.error) {
              document.getElementById('error-box').style.display = 'block';
              document.getElementById('error-text').innerText = 'Error: ' + data.error;
            } else {
              document.getElementById('error-box').style.display = 'none';
            }

            if (data.result) {
              document.getElementById('result-box').style.display = 'block';
              const successCount = data.result.success ? data.result.success.length : 0;
              const failedCount = data.result.failed ? data.result.failed.length : 0;
              document.getElementById('success-count').innerText = successCount;
              document.getElementById('failed-count').innerText = failedCount;
            } else {
              document.getElementById('result-box').style.display = 'none';
            }

            document.getElementById('logs').innerText = data.logs.join('\\n');
            const logsEl = document.getElementById('logs');
            logsEl.scrollTop = logsEl.scrollHeight;
          })
          .catch(err => console.log('Status update failed:', err));
      }

      updateStatus();
      setInterval(updateStatus, 1000);
    </script>
  </body>
</html>
"""


@app.get("/")
def index():
    state = get_ui_state()
    state["ui_build"] = UI_BUILD
    return render_template_string(DASHBOARD_HTML, **state)


@app.after_request
def add_no_cache_headers(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.post("/start")
def start():
    start_row = int(request.form.get("start_row", "1") or "1")
    end_raw = (request.form.get("end_row") or "").strip()
    end_row = int(end_raw) if end_raw else None

    start_ui_job(start_row=start_row, end_row=end_row)
    return redirect(url_for("index"))


@app.get("/api/status")
def api_status():
    status = get_ui_state()
    return jsonify(
        {
            "running": status["running"],
            "started_at": status["started_at"],
            "finished_at": status["finished_at"],
            "error": status["error"],
            "result": status["result"],
            "logs": status["logs"],
            "ui_build": UI_BUILD,
        }
    ), 200


@app.post("/api/jobs")
def api_create_job():
    data = request.get_json() or {}
    start_row = data.get("start_row", 1)
    end_row = data.get("end_row", None)

    if not isinstance(start_row, int) or start_row < 1:
        return jsonify({"error": "start_row must be an integer >= 1"}), 400
    if end_row is not None and (not isinstance(end_row, int) or end_row < start_row):
        return jsonify({"error": "end_row must be an integer >= start_row"}), 400

    return jsonify(create_api_job(start_row=start_row, end_row=end_row)), 202


@app.get("/api/jobs/<job_id>")
def api_get_job_status(job_id: str):
    job = get_api_job(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job), 200


@app.get("/api/jobs/<job_id>/logs")
def api_get_logs(job_id: str):
    logs = get_api_job_logs(job_id)
    if not logs:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(logs), 200


@app.get("/api/jobs")
def api_list_jobs():
    return jsonify(list_api_jobs()), 200


def run_server(host: str = "127.0.0.1", port: int = 5001) -> None:
    print(f"[START] API server running at http://{host}:{port}")
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    run_server()
