"""Application settings, loaded from environment / .env.

Single source of truth for configuration. Everything else imports `settings`
rather than reading os.environ directly, so config is typed and testable.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str

    # Embeddings
    embedding_provider: Literal["fastembed", "voyage"] = "fastembed"
    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_dim: int = 768
    voyage_api_key: str | None = None

    # LLMs — provider-agnostic via PydanticAI model strings ("google:gemini-2.5-pro").
    # Default provider is Google Gemini; swap the strings to change providers.
    gemini_api_key: str | None = None
    groq_api_key: str | None = None
    # Default provider is Groq (fast + generous free tier). Models use the
    # "provider:model" form; swap to "google:gemini-2.5-flash" etc. to change.
    llm_model_smart: str = "groq:openai/gpt-oss-120b"  # reasoning: QA, drafting
    llm_model_fast: str = "groq:openai/gpt-oss-20b"    # cheap: intent, slots
    anthropic_api_key: str | None = None               # optional Claude fallback

    # Observability
    logfire_token: str | None = None

    # CORS — comma-separated allowed origins. Add your deployed frontend URL here
    # in production, e.g. "http://localhost:3000,https://nyayasetu.vercel.app".
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
