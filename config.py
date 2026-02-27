from typing import Literal
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "sqlite:///./social_insights.db"

    # AI Provider
    AI_PROVIDER: Literal["claude", "openai"] = "claude"
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    AI_MODEL: str = "claude-sonnet-4-6"

    # X (Twitter) API v2
    X_BEARER_TOKEN: str = ""

    # Meta / Facebook
    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    META_ACCESS_TOKEN: str = ""
    FACEBOOK_PAGE_IDS: str = ""  # comma-separated

    # Threads API
    THREADS_ACCESS_TOKEN: str = ""

    # Collection schedule
    COLLECTION_INTERVAL_HOURS: int = 6
    POSTS_PER_SOURCE: int = 100

    class Config:
        env_file = ".env"


settings = Settings()
