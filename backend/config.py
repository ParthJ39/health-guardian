"""
Configuration management for Family Health Guardian.
Loads environment variables and provides type-safe configuration access.
"""
import os
from pydantic_settings import BaseSettings
from typing import Optional
from dotenv import load_dotenv
load_dotenv()


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Neo4j Configuration
    neo4j_uri: str = os.getenv("NEO4J_URI")
    neo4j_user: str = os.getenv("NEO4J_USER")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD")
    
    # FastAPI Settings
    api_host: str = os.getenv("API_HOST", "127.0.0.1")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    debug_mode: bool = os.getenv("DEBUG_MODE", "True").lower() == "true"
    
    # Session Settings
    session_timeout: int = int(os.getenv("SESSION_TIMEOUT", "3600"))
    max_upload_size: int = int(os.getenv("MAX_UPLOAD_SIZE", "10485760"))
    
    # Agent Settings
    max_graph_queries: int = int(os.getenv("MAX_GRAPH_QUERIES", "5"))

    # Shown whenever something sounds urgent. India: 112 (emergency), 108 (ambulance).
    emergency_numbers: str = os.getenv("EMERGENCY_NUMBERS", "112 or 108")
    # Used for patients who have no time zone of their own.
    default_timezone: str = os.getenv("DEFAULT_TIMEZONE", "Asia/Kolkata")

    # The bot. Empty: the app runs without it.
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")

    # OpenAI
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # .env also holds frontend settings


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance.
    
    Returns:
        Settings: The application settings
    """
    return settings
