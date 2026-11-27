"""APScheduler background worker that automatically publishes due scheduled jobs."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from backend.models import PublishJob, get_session
from backend.youtube_service import execute_publish_job

_scheduler: BackgroundScheduler | None = None


def process_due_jobs() -> list[dict]:
    """Find all Scheduled jobs with scheduled_at <= now(UTC) and publish them."""
    now = datetime.now(timezone.utc)
    db = get_session()
    try:
        due = (
            db.query(PublishJob)
            .filter(PublishJob.status == "Scheduled", PublishJob.scheduled_at.isnot(None))
            .all()
        )
        due_ids = []
        for job in due:
            sched = job.scheduled_at
            if sched.tzinfo is None:
                sched = sched.replace(tzinfo=timezone.utc)
            if sched <= now:
                due_ids.append(job.id)
    finally:
        db.close()

    results = []
    for jid in due_ids:
        try:
            results.append(execute_publish_job(jid))
        except Exception as exc:
            results.append({"job_id": jid, "status": "Failed", "error": str(exc)})
    return results


def start_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler
    interval = int(os.getenv("SCHEDULER_POLL_SECONDS", "15"))
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(process_due_jobs, "interval", seconds=interval, id="due_publish_poll")
    _scheduler.start()
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
