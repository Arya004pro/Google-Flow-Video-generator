"""Background job state and execution for UI and REST API."""

import logging
import threading
import uuid
from datetime import datetime

from automation_runner import run_automation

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

JOBS = {}
JOB_LOCK = threading.Lock()


def _append_log(msg: str, job_id: str | None = None) -> None:
    timestamp = datetime.now().strftime("%H:%M:%S")
    formatted = f"[{timestamp}] {msg}"

    if job_id is None:
        with JOB_LOCK:
            STATE["logs"].append(formatted)
            STATE["logs"] = STATE["logs"][-400:]
    else:
        with JOB_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["logs"].append(formatted)
                JOBS[job_id]["logs"] = JOBS[job_id]["logs"][-400:]


class UILogHandler(logging.Handler):
    def emit(self, record):
        _append_log(self.format(record))


class ExcludeWerkzeugFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return record.name != "werkzeug"


class JobLogHandler(logging.Handler):
    def __init__(self, job_id: str):
        super().__init__()
        self.job_id = job_id

    def emit(self, record):
        _append_log(self.format(record), job_id=self.job_id)


UI_HANDLER = UILogHandler()
UI_HANDLER.setLevel(logging.INFO)
UI_HANDLER.setFormatter(logging.Formatter("%(name)s: %(message)s"))
UI_HANDLER.addFilter(ExcludeWerkzeugFilter())


def _run_job(start_row: int, end_row: int | None, job_id: str | None = None) -> None:
    if job_id is None:
        root_logger = logging.getLogger()
        root_logger.addHandler(UI_HANDLER)

        _append_log(f"Starting automation for rows {start_row} to {end_row or 'end'}")
        try:
            result = run_automation(start_row=start_row, end_row=end_row)
            with JOB_LOCK:
                STATE["result"] = result
            _append_log("Automation finished.")
        except Exception as exc:
            with JOB_LOCK:
                STATE["error"] = str(exc)
            _append_log(f"Automation failed: {exc}")
        finally:
            with JOB_LOCK:
                STATE["running"] = False
                STATE["finished_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            try:
                root_logger.removeHandler(UI_HANDLER)
            except Exception:
                pass
        return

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

    _append_log(f"Starting automation for rows {start_row} to {end_row or 'end'}", job_id=job_id)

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


def get_ui_state() -> dict:
    with JOB_LOCK:
        return {
            "running": STATE["running"],
            "started_at": STATE["started_at"],
            "finished_at": STATE["finished_at"],
            "start_row": STATE["start_row"],
            "end_row": STATE["end_row"],
            "result": STATE["result"],
            "error": STATE["error"],
            "logs": list(STATE["logs"]),
        }


def start_ui_job(start_row: int, end_row: int | None) -> bool:
    with JOB_LOCK:
        if STATE["running"]:
            ts = datetime.now().strftime("%H:%M:%S")
            STATE["logs"].append(f"[{ts}] A job is already running. Wait for it to finish.")
            STATE["logs"] = STATE["logs"][-400:]
            return False

        STATE["start_row"] = start_row
        STATE["end_row"] = end_row
        STATE["running"] = True
        STATE["started_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        STATE["finished_at"] = None
        STATE["result"] = None
        STATE["error"] = None
        ts = datetime.now().strftime("%H:%M:%S")
        STATE["logs"] = [f"[{ts}] Job queued for rows {start_row} to {end_row or 'end'}"]

    thread = threading.Thread(target=_run_job, args=(start_row, end_row), daemon=True)
    thread.start()
    return True


def create_api_job(start_row: int, end_row: int | None) -> dict:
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

    thread = threading.Thread(target=_run_job, args=(start_row, end_row, job_id), daemon=True)
    thread.start()

    return {
        "job_id": job_id,
        "status": "queued",
        "start_row": start_row,
        "end_row": end_row,
    }


def get_api_job(job_id: str) -> dict | None:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return None
        return {
            "job_id": job_id,
            "status": job["status"],
            "start_row": job["start_row"],
            "end_row": job["end_row"],
            "started_at": job["started_at"],
            "finished_at": job["finished_at"],
            "result": job["result"],
            "error": job["error"],
        }


def get_api_job_logs(job_id: str) -> dict | None:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return None
        return {"job_id": job_id, "logs": list(job["logs"])}


def list_api_jobs() -> list[dict]:
    with JOB_LOCK:
        return [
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
