"""
Configuration management for the AI Workforce Assistant.
Loads settings from environment variables with sensible defaults.
"""
import os
from pathlib import Path
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Project paths
    PROJECT_ROOT: Path = Path(__file__).parent.parent
    DATA_DIR: Path = PROJECT_ROOT / "data"
    MODELS_DIR: Path = PROJECT_ROOT / "models"
    
    # HuggingFace Configuration
    HF_TOKEN: str = ""
    HF_MODEL_CACHE: str = ""
    
    # Fine-tuned Gemma 3n Inference Models (produced by Colab notebook)
    # These are fully merged, inference-ready models - no runtime merging needed
    # Gemma 3n is optimized for low-resource systems and runs efficiently on CPU/MPS
    SUMMARIZER_MODEL_PATH: str = "models/inference/summarizer"
    ACTION_ITEM_MODEL_PATH: str = "models/inference/action-items"
    
    # Embedding Model (using sentence-transformers)
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Optional OpenAI configuration for orchestrator (tool-calling, chat)
    OPENAI_API_KEY: str = ""
    # Default orchestration model (OpenAI GPT-5 series)
    OPENAI_MODEL: str = "gpt-5-nano"  # Fastest, most cost-efficient GPT-5 for tool-calling
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"

    
    # PostgreSQL configuration
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "ai_workforce_298a"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = ""
    
    # Slack configuration
    SLACK_CLIENT_ID: str = ""
    SLACK_CLIENT_SECRET: str = ""
    SLACK_REDIRECT_URI: str = "http://localhost:8000/api/slack/callback"
    SLACK_BOT_TOKEN: str = ""  # Set after OAuth
    
    # Application settings
    APP_SECRET_KEY: str = "change-me-in-production"
    DEBUG: bool = True
    
    @property
    def postgres_url(self) -> str:
        """Get PostgreSQL connection URL."""
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
    
    @property
    def postgres_async_url(self) -> str:
        """Get async PostgreSQL connection URL."""
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Convenience export
settings = get_settings()
