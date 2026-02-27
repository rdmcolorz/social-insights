from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from dependencies import get_db
from models import CollectionRun, RawPost, Signal, SignalGroup
from schemas import InsightsStats, SignalGroupOut

router = APIRouter()


@router.get("/insights/stats", response_model=InsightsStats)
def get_stats(db: Session = Depends(get_db)):
    total_posts = db.query(RawPost).count()

    posts_by_source: dict[str, int] = {}
    for source, in db.query(RawPost.source).distinct():
        posts_by_source[source] = db.query(RawPost).filter(RawPost.source == source).count()

    signals_by_category: dict[str, int] = {}
    for (cat,) in db.query(Signal.category).distinct():
        signals_by_category[cat] = db.query(Signal).filter(Signal.category == cat).count()

    total_signal_groups = db.query(SignalGroup).count()

    from models import FeatureBrief
    total_briefs = db.query(FeatureBrief).count()

    last_run = (
        db.query(CollectionRun)
        .filter(CollectionRun.status == "complete")
        .order_by(CollectionRun.finished_at.desc())
        .first()
    )
    last_collection = last_run.finished_at if last_run else None

    return InsightsStats(
        total_posts=total_posts,
        posts_by_source=posts_by_source,
        signals_by_category=signals_by_category,
        total_signal_groups=total_signal_groups,
        total_briefs=total_briefs,
        last_collection=last_collection,
    )


@router.get("/insights", response_model=list[SignalGroupOut])
def list_insights(
    category: str | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    q = db.query(SignalGroup)
    if category:
        q = q.filter(SignalGroup.category == category)
    return q.order_by(SignalGroup.signal_strength.desc()).limit(limit).all()


@router.get("/insights/{group_id}", response_model=SignalGroupOut)
def get_insight(group_id: int, db: Session = Depends(get_db)):
    group = db.query(SignalGroup).filter(SignalGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Signal group not found")
    return group
