import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import settings

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def _scheduled_pipeline():
    from database import SessionLocal
    from analysis.pipeline import run_full_pipeline
    from models import CollectionRun
    import json
    from datetime import datetime

    db = SessionLocal()
    try:
        run = CollectionRun(
            started_at=datetime.utcnow(),
            status="running",
            sources_run=json.dumps(["twitter", "facebook", "threads"]),
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        run_full_pipeline(db, run.id)
    except Exception as e:
        logger.exception(f"Scheduled pipeline error: {e}")
    finally:
        db.close()


def start_scheduler():
    scheduler.add_job(
        _scheduled_pipeline,
        IntervalTrigger(hours=settings.COLLECTION_INTERVAL_HOURS),
        id="full_pipeline",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(f"Scheduler started — running every {settings.COLLECTION_INTERVAL_HOURS}h")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
