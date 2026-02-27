import json
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from config import settings
from dependencies import get_db
from models import FeatureBrief
from schemas import FeatureBriefOut

router = APIRouter()


def _generate_brief(brief_id: int, top_n: int):
    from database import SessionLocal
    from analysis.pipeline import run_brief_generation

    db = SessionLocal()
    try:
        run_brief_generation(db, brief_id, top_n)
    finally:
        db.close()


@router.post("/briefs/generate", response_model=FeatureBriefOut, status_code=202)
def generate_brief(
    top_n: int = 20,
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
):
    title = f"Feature Brief — {datetime.utcnow().strftime('%Y-%m-%d')}"
    brief = FeatureBrief(
        title=title,
        generated_at=datetime.utcnow(),
        ai_provider=settings.AI_PROVIDER,
        ai_model=settings.AI_MODEL,
        status="generating",
        signal_group_ids=json.dumps([]),
    )
    db.add(brief)
    db.commit()
    db.refresh(brief)
    background_tasks.add_task(_generate_brief, brief.id, top_n)
    return brief


@router.get("/briefs", response_model=list[FeatureBriefOut])
def list_briefs(limit: int = 20, db: Session = Depends(get_db)):
    return (
        db.query(FeatureBrief)
        .order_by(FeatureBrief.generated_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/briefs/{brief_id}", response_model=FeatureBriefOut)
def get_brief(brief_id: int, db: Session = Depends(get_db)):
    brief = db.query(FeatureBrief).filter(FeatureBrief.id == brief_id).first()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief
