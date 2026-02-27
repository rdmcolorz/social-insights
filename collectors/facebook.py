import logging
import time
from datetime import datetime
from typing import List

import requests

from collectors.base import BaseCollector
from config import settings
from schemas import RawPostCreate

logger = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.facebook.com/v22.0"


class FacebookCollector(BaseCollector):
    source_name = "facebook"

    def _get(self, path: str, params: dict) -> dict:
        params["access_token"] = settings.META_ACCESS_TOKEN
        retries = 0
        while True:
            resp = requests.get(f"{GRAPH_BASE}{path}", params=params, timeout=30)
            if resp.status_code == 429:
                retries += 1
                if retries > 4:
                    logger.warning("Facebook rate limit exceeded after retries")
                    return {}
                wait = 2 ** retries
                logger.info(f"Facebook rate limit — waiting {wait}s")
                time.sleep(wait)
                continue
            if not resp.ok:
                logger.error(f"Facebook API error {resp.status_code}: {resp.text[:200]}")
                return {}
            return resp.json()

    def collect(self, query: str, max_results: int) -> List[RawPostCreate]:
        """query is ignored — Facebook collector uses configured page IDs."""
        return self.collect_all(max_results)

    def collect_all(self, max_results: int) -> List[RawPostCreate]:
        page_ids = [p.strip() for p in settings.FACEBOOK_PAGE_IDS.split(",") if p.strip()]
        if not page_ids:
            logger.info("No FACEBOOK_PAGE_IDS configured — skipping Facebook collection")
            return []

        posts: List[RawPostCreate] = []
        per_page = max(max_results // len(page_ids), 5)

        for page_id in page_ids:
            data = self._get(
                f"/{page_id}/feed",
                {
                    "fields": "id,message,story,created_time,likes.summary(true),comments.summary(true)",
                    "limit": per_page,
                },
            )
            for item in data.get("data", []):
                text = item.get("message") or item.get("story") or ""
                if not text:
                    continue
                likes = item.get("likes", {}).get("summary", {}).get("total_count", 0)
                replies = item.get("comments", {}).get("summary", {}).get("total_count", 0)
                created_raw = item.get("created_time")
                posted_at = datetime.fromisoformat(created_raw.replace("Z", "+00:00")) if created_raw else None
                post_id = item.get("id", "")
                posts.append(
                    RawPostCreate(
                        source="facebook",
                        external_id=post_id,
                        text=text,
                        likes=likes,
                        replies=replies,
                        url=f"https://www.facebook.com/{post_id.replace('_', '/posts/')}",
                        posted_at=posted_at,
                    )
                )
        return posts
