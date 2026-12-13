"""Observe an autonomous Full TUI queue sequence without assuming job IDs.

Evaluation-only code. The caller owns the PTY and must keep draining it.
"""

import json
import time
from pathlib import Path


TERMINAL = {"returned", "failed", "unknown"}
REPORT_KINDS = {"pipeline_reports": "native_pipeline_v1",
                "harness_reports": "native_harness_training_v1"}


def recorded_reports(root: Path, jobs, field: str):
    """Read only reports named by saved parent receipts; preserve job association."""
    if field not in REPORT_KINDS:
        raise ValueError("unsupported report field")
    root = root.resolve()
    found = []
    for job in jobs:
        session = job.get("session")
        if not isinstance(session, str) or not session.startswith("queue-"):
            continue
        for name in job.get(field) or []:
            if not isinstance(name, str):
                raise ValueError("non-string report path")
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or relative.name != "report.json":
                raise ValueError("invalid recorded report path")
            path = (root / relative).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError("recorded report is missing or escapes workspace")
            report = json.loads(path.read_text())
            if report.get("kind") != REPORT_KINDS[field] or report.get("run") != str(relative.parent):
                raise ValueError("recorded report identity differs")
            leaf = relative.parent.name
            if not (leaf.startswith(session + "-") if field == "harness_reports"
                    else f"-{session}-" in leaf):
                raise ValueError("report belongs to a different parent session")
            found.append({"job_id": job["id"], "session": session,
                          "path": name, "report": report})
    return found


def snapshot(queue_record: Path, journal: Path):
    jobs = json.loads(queue_record.read_text()).get("jobs", []) if queue_record.exists() else []
    events = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    ids = [job["id"] for job in jobs]
    if len(ids) != len(set(ids)):
        raise ValueError("queue contains duplicate job IDs")
    pending = [job["id"] for job in jobs if job.get("status") not in TERMINAL]
    followups = [event for event in events if event.get("type") == "tui_queue_followup_start"]
    return {"jobs": jobs, "events": events, "pending": pending, "followups": followups}


def observe(queue_record: Path, journal: Path, drain, alive, *, start_timeout=60,
            wall_timeout=1200, settle_seconds=5):
    """Return saved relationships after all model-created jobs and followups settle."""
    started = time.monotonic()
    deadline = started + wall_timeout
    stable_since = None
    last_signature = None
    while time.monotonic() < deadline:
        drain()
        if not alive():
            raise RuntimeError("Full TUI exited before queue sequence settled")
        state = snapshot(queue_record, journal)
        if not state["events"] and time.monotonic() - started > start_timeout:
            raise TimeoutError("foreground TUI turn did not start")
        jobs = state["jobs"]
        queued = [event for event in state["events"] if event.get("type") == "tool_end"
                  and event.get("name") in ("queue_job", "queue_pipeline", "queue_harness", "queue_repair_chain")
                  and event.get("is_error") is not True]
        followed = {job_id for event in state["followups"] for job_id in event.get("ids", [])}
        all_followed = all(job["id"] in followed for job in jobs)
        signature = (tuple((job["id"], job.get("status")) for job in jobs),
                     len(state["events"]), len(state["followups"]))
        event_types = [event.get("type") for event in state["events"]]
        final_turn_done = bool(state["followups"]) and event_types[-1:] == ["done"]
        if jobs and queued and not state["pending"] and all_followed and final_turn_done:
            if signature != last_signature:
                stable_since = time.monotonic()
            elif stable_since is not None and time.monotonic() - stable_since >= settle_seconds:
                return state
        else:
            stable_since = None
        last_signature = signature
    raise TimeoutError("autonomous queue sequence exceeded wall limit")
