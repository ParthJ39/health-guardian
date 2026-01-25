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
    
    # Google Gemini API
    google_api_key: str = os.getenv("GOOGLE_API_KEY")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
    
    # Neo4j Configuration
    neo4j_uri: str = os.getenv("NEO4J_URI")
    neo4j_user: str = os.getenv("NEO4J_USER")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD")
    
    # FastAPI Settings
    api_host: str = os.getenv("API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    debug_mode: bool = os.getenv("DEBUG_MODE", "True").lower() == "true"
    
    # Session Settings
    session_timeout: int = int(os.getenv("SESSION_TIMEOUT", "3600"))
    max_upload_size: int = int(os.getenv("MAX_UPLOAD_SIZE", "10485760"))
    
    # Agent Settings
    agent_temperature: float = float(os.getenv("AGENT_TEMPERATURE", "0.7"))
    max_graph_queries: int = int(os.getenv("MAX_GRAPH_QUERIES", "5"))
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance.
    
    Returns:
        Settings: The application settings
    """
    return settings
