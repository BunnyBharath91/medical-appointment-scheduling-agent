from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

    # LLM configuration
    # Options: 'huggingface' (free, no API key needed), 'groq' (free), 'openai' (paid), 'ollama' (local)
    llm_provider: str = 'huggingface'  # Default to Hugging Face (free, no API key needed)
    llm_model: str = 'mistralai/Mistral-7B-Instruct-v0.2'  # Free public model, no API key needed
    openai_api_key: str | None = None
    groq_api_key: str | None = None  # Free API key from https://console.groq.com
    huggingface_api_key: str | None = None  # Optional - improves rate limits
    ollama_base_url: str = 'http://localhost:11434'

    # Calendly
    calendly_api_key: str | None = None
    calendly_user_url: str | None = None

    # Vector database
    vector_db: Literal['chromadb'] = 'chromadb'
    vector_db_path: str = './data/vectordb'

    # Clinic configuration
    clinic_name: str = 'HealthCare Plus Clinic'
    clinic_phone: str = '+1-555-123-4567'
    timezone: str = 'Asia/Kolkata'  # India timezone

    # Application ports
    backend_port: int = 8000
    frontend_port: int = 3000


@lru_cache
def get_settings() -> AppSettings:
    """Return a cached settings instance."""

    return AppSettings()
