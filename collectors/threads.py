import logging
import time
from datetime import datetime
from typing import List

import requests

from collectors.base import BaseCollector
from config import settings
from schemas import RawPostCreate

logger = logging.getLogger(__name__)

THREADS_BASE = "https://graph.threads.net/v1.0"

QUERIES = [
    "frustrated broken disappointed",
    "I wish feature request would love",
    "trending popular viral",
]


class ThreadsCollector(BaseCollector):
    source_name = "threads"

    def _get(self, path: str, params: dict) -> dict:
        params["access_token"] = settings.THREADS_ACCESS_TOKEN
        retries = 0
        while True:
            resp = requests.get(f"{THREADS_BASE}{path}", params=params, timeout=30)
            if resp.status_code == 429:
                retries += 1
                if retries > 4:
                    logger.warning("Threads rate limit exceeded after retries")
                    return {}
                wait = 2 ** retries
                logger.info(f"Threads rate limit — waiting {wait}s")
                time.sleep(wait)
                continue
            if not resp.ok:
                logger.error(f"Threads API error {resp.status_code}: {resp.text[:200]}")
                return {}
            return resp.json()

    def collect(self, query: str, max_results: int) -> List[RawPostCreate]:
        if not settings.THREADS_ACCESS_TOKEN:
            logger.info("No THREADS_ACCESS_TOKEN configured — skipping Threads collection")
            return []

        posts: List[RawPostCreate] = []
        data = self._get(
            "/search",
            {
                "q": query,
                "type": "MEDIA",
                "limit": min(max_results, 50),
                "fields": "id,text,timestamp,like_count,replies_count,username,permalink",
            },
        )
        for item in data.get("data", []):
            text = item.get("text") or ""
            if not text:
                continue
            ts_raw = item.get("timestamp")
            posted_at = datetime.fromisoformat(ts_raw.replace("Z", "+00:00")) if ts_raw else None
            posts.append(
                RawPostCreate(
                    source="threads",
                    external_id=str(item.get("id", "")),
                    text=text,
                    author_handle=item.get("username"),
                    likes=item.get("like_count", 0),
                    replies=item.get("replies_count", 0),
                    url=item.get("permalink"),
                    posted_at=posted_at,
                )
            )
        return posts

    def collect_all(self, max_results: int) -> List[RawPostCreate]:
        all_posts: List[RawPostCreate] = []
        per_query = max(max_results // len(QUERIES), 5)
        for query in QUERIES:
            all_posts.extend(self.collect(query, per_query))
        return all_posts
