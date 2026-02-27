import json
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from dependencies import get_db
from models import CollectionRun
from schemas import CollectionRunOut

router = APIRouter()


def _run_pipeline(run_id: int):
    from database import SessionLocal
    from analysis.pipeline import run_full_pipeline

    db = SessionLocal()
    try:
        run_full_pipeline(db, run_id)
    finally:
        db.close()


@router.post("/collections/run", response_model=CollectionRunOut, status_code=202)
def trigger_collection(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    run = CollectionRun(
        started_at=datetime.utcnow(),
        status="running",
        sources_run=json.dumps(["twitter", "facebook", "threads"]),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(_run_pipeline, run.id)
    return run


@router.get("/collections", response_model=list[CollectionRunOut])
def list_collections(limit: int = 20, db: Session = Depends(get_db)):
    return (
        db.query(CollectionRun)
        .order_by(CollectionRun.started_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/collections/{run_id}", response_model=CollectionRunOut)
def get_collection(run_id: int, db: Session = Depends(get_db)):
    run = db.query(CollectionRun).filter(CollectionRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Collection run not found")
    return run
