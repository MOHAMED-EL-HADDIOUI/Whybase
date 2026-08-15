"""Configuration management for the Institutional Knowledge Agent."""

import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Optional


load_dotenv()


class Config(BaseModel):
    """Configuration settings for the agent."""
    
    # OpenAI API (or compatible API)
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    openai_base_url: Optional[str] = Field(default_factory=lambda: os.getenv("OPENAI_BASE_URL"))
    
    # Slack configuration
    slack_bot_token: Optional[str] = Field(default_factory=lambda: os.getenv("SLACK_BOT_TOKEN"))
    slack_app_token: Optional[str] = Field(default_factory=lambda: os.getenv("SLACK_APP_TOKEN"))
    slack_channels: list[str] = Field(default_factory=lambda: os.getenv("SLACK_CHANNELS", "general,random").split(","))
    
    # Google Docs configuration
    google_credentials_path: Optional[str] = Field(default_factory=lambda: os.getenv("GOOGLE_CREDENTIALS_PATH"))
    google_docs_folder_ids: list[str] = Field(default_factory=list)
    
    # Vector store configuration
    chroma_persist_directory: str = Field(default="./chroma_db")
    chroma_collection_name: str = Field(default="institutional_knowledge")
    
    # Agent configuration
    ingestion_interval_seconds: int = Field(default=300)  # 5 minutes
    contradiction_check_interval_seconds: int = Field(default=3600)  # 1 hour
    max_documents_per_batch: int = Field(default=50)
    
    # Decision extraction
    decision_confidence_threshold: float = Field(default=0.7)
    
    @property
    def is_slack_enabled(self) -> bool:
        """Check if Slack integration is configured."""
        return bool(self.slack_bot_token and self.slack_app_token)
    
    @property
    def is_google_docs_enabled(self) -> bool:
        """Check if Google Docs integration is configured."""
        return bool(self.google_credentials_path)
    
    @property
    def llm_client_config(self) -> dict:
        """Get LLM client configuration."""
        config_dict = {"api_key": self.openai_api_key}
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
