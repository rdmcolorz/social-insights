import logging
import time
from datetime import datetime, timezone
from typing import List

import tweepy

from collectors.base import BaseCollector
from config import settings
from schemas import RawPostCreate

logger = logging.getLogger(__name__)

QUERIES = [
    "(frustrated OR broken OR disappointed OR hate OR failing) -is:retweet lang:en",
    "(I wish OR please add OR feature request OR would love if) -is:retweet lang:en",
    "(min_retweets:10) -is:retweet lang:en",
]


class TwitterCollector(BaseCollector):
    source_name = "twitter"

    def __init__(self):
        self._client = tweepy.Client(
            bearer_token=settings.X_BEARER_TOKEN,
            wait_on_rate_limit=False,
        )

    def collect(self, query: str, max_results: int) -> List[RawPostCreate]:
        posts: List[RawPostCreate] = []
        per_page = min(max_results, 100)
        retries = 0

        while True:
            try:
                response = self._client.search_recent_tweets(
                    query=query,
                    max_results=per_page,
                    tweet_fields=["id", "text", "author_id", "created_at",
                                  "public_metrics", "entities"],
                )
                break
            except tweepy.errors.TooManyRequests:
                retries += 1
                if retries > 4:
                    logger.warning("Twitter rate limit exceeded after retries")
                    return posts
                wait = 2 ** retries
                logger.info(f"Twitter rate limit — waiting {wait}s")
                time.sleep(wait)
            except tweepy.errors.TweepyException as e:
                logger.error(f"Twitter API error: {e}")
                return posts

        if not response.data:
            return posts

        for tweet in response.data:
            metrics = tweet.public_metrics or {}
            posts.append(
                RawPostCreate(
                    source="twitter",
                    external_id=str(tweet.id),
                    text=tweet.text,
                    author_id=str(tweet.author_id) if tweet.author_id else None,
                    likes=metrics.get("like_count", 0),
                    shares=metrics.get("retweet_count", 0),
                    replies=metrics.get("reply_count", 0),
                    url=f"https://twitter.com/i/web/status/{tweet.id}",
                    posted_at=tweet.created_at,
                )
            )
        return posts

    def collect_all(self, max_results: int) -> List[RawPostCreate]:
        all_posts: List[RawPostCreate] = []
        per_query = max(max_results // len(QUERIES), 10)
        for query in QUERIES:
            all_posts.extend(self.collect(query, per_query))
        return all_posts
