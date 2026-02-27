import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from sqlalchemy.orm import Session

from analysis.aggregator import aggregate_signals
from analysis.classifier import classify_posts
from config import settings
from models import CollectionRun, FeatureBrief, RawPost, SignalGroup
from schemas import RawPostCreate

logger = logging.getLogger(__name__)


def _save_posts(db: Session, posts: list[RawPostCreate]) -> int:
    """Insert posts, skip duplicates. Returns count of newly saved posts."""
    saved = 0
    for post in posts:
        exists = (
            db.query(RawPost)
            .filter(RawPost.source == post.source, RawPost.external_id == post.external_id)
            .first()
        )
        if exists:
            continue
        db.add(RawPost(**post.model_dump()))
        saved += 1
    db.commit()
    return saved


def run_full_pipeline(db: Session, run_id: int):
    """Collect → classify → aggregate. Updates CollectionRun record."""
    run = db.query(CollectionRun).filter(CollectionRun.id == run_id).first()
    if not run:
        logger.error(f"CollectionRun {run_id} not found")
        return

    try:
        # --- Collection ---
        from collectors.facebook import FacebookCollector
        from collectors.threads import ThreadsCollector
        from collectors.twitter import TwitterCollector

        collectors = []
        if settings.X_BEARER_TOKEN:
            collectors.append(TwitterCollector())
        if settings.META_ACCESS_TOKEN:
            collectors.append(FacebookCollector())
        if settings.THREADS_ACCESS_TOKEN:
            collectors.append(ThreadsCollector())

        all_posts: list[RawPostCreate] = []

        def _collect(collector):
            return collector.collect_all(settings.POSTS_PER_SOURCE)

        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(_collect, c): c.source_name for c in collectors}
            for future in as_completed(futures):
                source = futures[future]
                try:
                    posts = future.result()
                    all_posts.extend(posts)
                    logger.info(f"Collected {len(posts)} posts from {source}")
                except Exception as e:
                    logger.error(f"Collector {source} failed: {e}")

        saved = _save_posts(db, all_posts)
        logger.info(f"Saved {saved} new posts")

        # --- Classification ---
        classified = classify_posts(db)
        logger.info(f"Classified {classified} posts")

        # --- Aggregation ---
        groups = aggregate_signals(db)
        logger.info(f"Upserted {groups} signal groups")

        run.status = "complete"
        run.finished_at = datetime.utcnow()
        run.posts_collected = saved

    except Exception as e:
        logger.exception(f"Pipeline failed: {e}")
        run.status = "failed"
        run.finished_at = datetime.utcnow()
        run.error_message = str(e)

    db.commit()


def run_brief_generation(db: Session, brief_id: int, top_n: int = 20):
    """Generate a feature brief from top signal groups."""
    from analysis.ai_client import get_ai_response

    brief = db.query(FeatureBrief).filter(FeatureBrief.id == brief_id).first()
    if not brief:
        logger.error(f"FeatureBrief {brief_id} not found")
        return

    try:
        top_groups = (
            db.query(SignalGroup)
            .order_by(SignalGroup.signal_strength.desc())
            .limit(top_n)
            .all()
        )

        if not top_groups:
            brief.status = "failed"
            brief.summary_md = "# No signal groups available\n\nRun a collection first."
            db.commit()
            return

        group_data = [
            {
                "id": g.id,
                "theme": g.theme,
                "category": g.category,
                "signal_count": g.signal_count,
                "signal_strength": round(g.signal_strength, 2),
                "sources": json.loads(g.sources or "[]"),
                "top_examples": json.loads(g.top_examples or "[]"),
            }
            for g in top_groups
        ]

        today = datetime.utcnow().strftime("%Y-%m-%d")

        system_prompt = f"""You are a senior product manager writing a feature brief for your engineering team.
You have been given a ranked list of user signals collected from X (Twitter), Facebook, and Threads.
Each signal represents a cluster of user posts expressing a pain point, feature request, or market trend.

Write a clear, prioritized feature brief in Markdown with the following sections:

# Feature Brief — {today}

## Executive Summary
2-3 sentences summarizing the biggest opportunities.

## Priority Feature Ideas
For each top signal group, write a feature idea card:
### [Feature Idea Title]
**Signal Strength:** [score] | **Category:** [category] | **Sources:** [sources]
**User Signal:** [what users are saying]
**Proposed Feature:** [concrete feature idea]
**Why Now:** [why this matters given the signal volume]

## Competitor Landscape
Only include this section if competitor mentions were present. Summarize what competitors were mentioned and what users praised or criticized about them.

## Recommended Next Steps
3-5 bullet points.

Be specific and actionable. Do not pad with filler content."""

        user_prompt = json.dumps(group_data)
        summary_md = get_ai_response(system_prompt, user_prompt)

        brief.summary_md = summary_md
        brief.status = "complete"
        brief.signal_group_ids = json.dumps([g.id for g in top_groups])

    except Exception as e:
        logger.exception(f"Brief generation failed: {e}")
        brief.status = "failed"
        brief.error_message = str(e)

    db.commit()
