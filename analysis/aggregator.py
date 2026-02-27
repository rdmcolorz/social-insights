import json
import logging
from datetime import datetime
from typing import List

from sqlalchemy.orm import Session

from models import RawPost, Signal, SignalGroup

logger = logging.getLogger(__name__)

CATEGORIES = ["pain_point", "feature_request", "competitor_mention", "general_trend", "other"]


def aggregate_signals(db: Session) -> int:
    """Group signals into SignalGroups. Returns number of groups upserted."""
    total_upserted = 0
    for category in CATEGORIES:
        signals = (
            db.query(Signal)
            .filter(Signal.category == category)
            .all()
        )
        if not signals:
            continue

        groups = _group_by_keywords(signals)
        for group_signals in groups:
            _upsert_group(db, category, group_signals)
            total_upserted += 1

    db.commit()
    return total_upserted


def _group_by_keywords(signals: List[Signal]) -> List[List[Signal]]:
    """Group signals that share 2+ keywords within the same category."""
    groups: List[List[Signal]] = []
    assigned = set()

    for i, sig in enumerate(signals):
        if i in assigned:
            continue
        kw_i = set(json.loads(sig.keywords or "[]"))
        group = [sig]
        assigned.add(i)
        for j, other in enumerate(signals):
            if j <= i or j in assigned:
                continue
            kw_j = set(json.loads(other.keywords or "[]"))
            if len(kw_i & kw_j) >= 2:
                group.append(other)
                assigned.add(j)
        groups.append(group)

    return groups


def _upsert_group(db: Session, category: str, signals: List[Signal]):
    """Create or update a SignalGroup for the given signals."""
    # Derive theme from the most common keywords across the group
    all_keywords: List[str] = []
    for sig in signals:
        all_keywords.extend(json.loads(sig.keywords or "[]"))

    keyword_counts: dict[str, int] = {}
    for kw in all_keywords:
        keyword_counts[kw] = keyword_counts.get(kw, 0) + 1
    top_keywords = sorted(keyword_counts, key=lambda k: -keyword_counts[k])[:3]
    theme = ", ".join(top_keywords) if top_keywords else "General"

    # Load raw posts for engagement scoring
    raw_post_ids = [s.raw_post_id for s in signals]
    raw_posts = db.query(RawPost).filter(RawPost.id.in_(raw_post_ids)).all()
    post_map = {p.id: p for p in raw_posts}

    avg_likes = sum(post_map.get(s.raw_post_id, RawPost()).likes or 0 for s in signals) / len(signals)
    avg_shares = sum(post_map.get(s.raw_post_id, RawPost()).shares or 0 for s in signals) / len(signals)
    avg_replies = sum(post_map.get(s.raw_post_id, RawPost()).replies or 0 for s in signals) / len(signals)

    engagement_score = min((avg_likes + avg_shares * 2 + avg_replies) / 100, 1.0)
    unique_sources = {post_map[s.raw_post_id].source for s in signals if s.raw_post_id in post_map}
    source_diversity = len(unique_sources) / 3.0
    count = len(signals)
    signal_strength = (count * 0.5) + (engagement_score * 0.3) + (source_diversity * 0.2)

    # Top 5 examples by engagement
    sorted_posts = sorted(
        raw_posts,
        key=lambda p: (p.likes or 0) + (p.shares or 0) * 2 + (p.replies or 0),
        reverse=True,
    )
    top_examples = [p.text[:280] for p in sorted_posts[:5]]

    # Try to find an existing group with same category + overlapping theme keywords
    existing = (
        db.query(SignalGroup)
        .filter(SignalGroup.category == category, SignalGroup.theme == theme)
        .first()
    )

    if existing:
        existing.signal_count = count
        existing.signal_strength = signal_strength
        existing.sources = json.dumps(list(unique_sources))
        existing.top_examples = json.dumps(top_examples)
        existing.updated_at = datetime.utcnow()
    else:
        group = SignalGroup(
            category=category,
            theme=theme,
            signal_count=count,
            signal_strength=signal_strength,
            sources=json.dumps(list(unique_sources)),
            top_examples=json.dumps(top_examples),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.add(group)
