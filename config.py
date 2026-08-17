"""Configuration management for Whybase — the institutional knowledge agent."""

import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Optional


load_dotenv()


def _env_list(name: str, default: str = "") -> list[str]:
    """Parse a comma-separated env var into a clean list of strings."""
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


class Config(BaseModel):
    """Configuration settings for the agent.

    All values are env-driven. Tunable thresholds (AI-09) are documented
    inline with their defaults and the effect of raising/lowering them.
    """

    # OpenAI API (or compatible API)
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    openai_base_url: Optional[str] = Field(default_factory=lambda: os.getenv("OPENAI_BASE_URL"))

    # Slack configuration
    slack_bot_token: Optional[str] = Field(default_factory=lambda: os.getenv("SLACK_BOT_TOKEN"))
    slack_app_token: Optional[str] = Field(default_factory=lambda: os.getenv("SLACK_APP_TOKEN"))
    slack_channels: list[str] = Field(
        default_factory=lambda: _env_list("SLACK_CHANNELS", "general,random")
    )
    # Upper bound of messages fetched per channel per sync run (paginated).
    slack_max_messages_per_channel: int = Field(
        default_factory=lambda: int(os.getenv("SLACK_MAX_MESSAGES_PER_CHANNEL", "1000"))
    )

    # Google Docs configuration
    google_credentials_path: Optional[str] = Field(default_factory=lambda: os.getenv("GOOGLE_CREDENTIALS_PATH"))
    # SW-03 fix: folder IDs are now loaded from GOOGLE_DOCS_FOLDER_IDS
    # (comma-separated Drive folder IDs to crawl for decision documents).
    google_docs_folder_ids: list[str] = Field(
        default_factory=lambda: _env_list("GOOGLE_DOCS_FOLDER_IDS")
    )

    # Transcript configuration
    transcript_directory: str = Field(default_factory=lambda: os.getenv("TRANSCRIPT_DIRECTORY", "./transcripts"))

    # Vector store configuration
    chroma_persist_directory: str = Field(default="./chroma_db")
    chroma_collection_name: str = Field(default_factory=lambda: os.getenv("CHROMA_COLLECTION_NAME", "institutional_knowledge"))

    # Agent configuration
    ingestion_interval_seconds: int = Field(default=300)  # 5 minutes
    contradiction_check_interval_seconds: int = Field(default=3600)  # 1 hour
    max_documents_per_batch: int = Field(default=50)

    # --- Decision extraction thresholds (AI-09: env-tunable, documented) ---
    # Minimum LLM confidence for an extracted decision to be stored.
    # Raise (e.g. 0.85) for higher precision; lower (e.g. 0.5) for recall.
    decision_confidence_threshold: float = Field(
        default_factory=lambda: float(os.getenv("DECISION_CONFIDENCE_THRESHOLD", "0.7"))
    )
    # Maximum characters per LLM extraction chunk. Documents longer than
    # this are split (AI-03). ~6000 chars ≈ 1500 tokens, leaving headroom
    # for the prompt and response within typical 4k-8k context windows.
    extraction_chunk_chars: int = Field(
        default_factory=lambda: int(os.getenv("EXTRACTION_CHUNK_CHARS", "6000"))
    )

    # --- Contradiction detection thresholds (AI-09) ---
    # Minimum LLM confidence for a detected contradiction to be reported.
    contradiction_confidence_threshold: float = Field(
        default_factory=lambda: float(os.getenv("CONTRADICTION_CONFIDENCE_THRESHOLD", "0.6"))
    )
    # Embedding-similarity prefilter (AI-01): pairs with cosine similarity
    # below this value are never sent to the LLM (they can't plausibly be
    # about the same topic). 0.0 disables the prefilter (full O(n^2)).
    contradiction_similarity_prefilter: float = Field(
        default_factory=lambda: float(os.getenv("CONTRADICTION_SIMILARITY_PREFILTER", "0.35"))
    )

    # --- LLM call behavior (AI-04, AI-11) ---
    llm_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
    )
    llm_max_retries: int = Field(
        default_factory=lambda: int(os.getenv("LLM_MAX_RETRIES", "3"))
    )
    # Max concurrent LLM calls for extraction/contradiction batches (AI-11).
    llm_concurrency: int = Field(
        default_factory=lambda: int(os.getenv("LLM_CONCURRENCY", "4"))
    )

    # --- API server (SW-01, SW-15) ---
    # Optional bearer token protecting all API routes. Empty = auth disabled
    # (server then binds localhost-only for safety).
    api_key: Optional[str] = Field(default_factory=lambda: os.getenv("API_KEY"))
    # Comma-separated allowed CORS origins. Defaults to open wildcard for
    # local development; set explicitly in production.
    cors_origins: list[str] = Field(
        default_factory=lambda: _env_list("CORS_ORIGINS", "*")
    )
    api_host: str = Field(default_factory=lambda: os.getenv("API_HOST", "127.0.0.1"))
    api_port: int = Field(default_factory=lambda: int(os.getenv("API_PORT", "8000")))
    # Simple in-memory rate limiting (SW-15): N requests per window per client IP.
    rate_limit_requests: int = Field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_REQUESTS", "120"))
    )
    rate_limit_window_seconds: int = Field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
    )

    @property
    def is_slack_enabled(self) -> bool:
        """Check if Slack integration is configured."""
        return bool(self.slack_bot_token and self.slack_app_token)

    @property
    def is_google_docs_enabled(self) -> bool:
        """Check if Google Docs integration is configured."""
        return bool(self.google_credentials_path)

    @property
    def uses_openai_embeddings(self) -> bool:
        """True when OpenAI embeddings are active (key set, no custom base URL).

        Mirrors the embedding selection rule in storage/vector_store.py and
        is stamped into vector-store metadata (AI-07) so an embedding switch
        over existing data can be detected and refused.
        """
        return bool(
            self.openai_api_key
            and self.openai_api_key != "your_openai_api_key_here"
            and not self.openai_base_url
        )

    # The .env.example placeholder. Anywhere a key is consumed, this value
    # must behave exactly like "no key set" (no-key degradation).
    _PLACEHOLDER_KEY = "your_openai_api_key_here"

    @property
    def llm_available(self) -> bool:
        """True when a real (non-placeholder) LLM API key is configured."""
        return bool(
            self.openai_api_key
            and self.openai_api_key != self._PLACEHOLDER_KEY
        )

    @property
    def llm_client_config(self) -> dict:
        """Get LLM client configuration.

        The placeholder key is treated as unset: passing it to ChatOpenAI
        fails pydantic's API-key validation, which would crash the module
        singletons at import time instead of degrading gracefully (AI-15).
        """
        config_dict: dict = {}
        if self.llm_available:
            config_dict["api_key"] = self.openai_api_key
        if self.openai_base_url:
            config_dict["base_url"] = self.openai_base_url
        return config_dict

    def validate(self) -> bool:
        """Validate that required configuration is present."""
        if not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")
        return True


# Global config instance
config = Config()
