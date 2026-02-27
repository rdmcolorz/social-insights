import json
import logging
from datetime import datetime
from typing import List

from sqlalchemy.orm import Session

from analysis.ai_client import get_ai_response
from models import RawPost, Signal

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a product intelligence analyst. Your job is to classify social media posts \
to surface user pain points, feature requests, competitor mentions, and market trends.

For each post, return a JSON object with:
- "id": the post ID (integer)
- "category": one of ["pain_point", "feature_request", "competitor_mention", "general_trend", "other"]
- "summary": a single sentence describing the core signal (e.g., "Users frustrated with slow export times")
- "keywords": array of 3-5 relevant keywords
- "competitor_name": name of the competitor if category is competitor_mention, else null
- "confidence": float 0.0-1.0

Return a JSON array only. No explanation text."""

BATCH_SIZE = 20


def classify_posts(db: Session) -> int:
    """Classify all unprocessed RawPost records. Returns count of newly classified posts."""
    unclassified = (
        db.query(RawPost)
        .filter(RawPost.is_classified == False)  # noqa: E712
        .all()
    )
    if not unclassified:
        logger.info("No unclassified posts found")
        return 0

    total = 0
    for i in range(0, len(unclassified), BATCH_SIZE):
        batch = unclassified[i : i + BATCH_SIZE]
        classified = _classify_batch(batch)
        if not classified:
            continue

        classified_map = {item["id"]: item for item in classified}
        for post in batch:
            result = classified_map.get(post.id)
            if not result:
                continue
            signal = Signal(
                raw_post_id=post.id,
                category=result.get("category", "other"),
                summary=result.get("summary", ""),
                keywords=json.dumps(result.get("keywords", [])),
                competitor_name=result.get("competitor_name"),
                confidence=float(result.get("confidence", 0.0)),
                classified_at=datetime.utcnow(),
            )
            db.add(signal)
            post.is_classified = True
            total += 1

        db.commit()
        logger.info(f"Classified batch {i // BATCH_SIZE + 1}: {len(batch)} posts")

    return total


def _classify_batch(posts: List[RawPost]) -> List[dict]:
    payload = [
        {
            "id": p.id,
            "source": p.source,
            "text": p.text,
            "likes": p.likes,
            "shares": p.shares,
            "replies": p.replies,
        }
        for p in posts
    ]
    user_prompt = json.dumps(payload)

    try:
        raw = get_ai_response(SYSTEM_PROMPT, user_prompt)
        # Strip markdown code fences if present
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw)
    except Exception as e:
        logger.error(f"Classification batch failed: {e}")
        return []
