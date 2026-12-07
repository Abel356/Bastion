from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Bastion"
    environment: str = "development"
    cohere_api_key: str | None = None
    cohere_chat_model: str = "command-a-plus-05-2026"
    cohere_embed_model: str = "embed-v4.0"
    cohere_rerank_model: str = "rerank-v5.0-fast"
    database_url: str = "sqlite:///./bastion.db"
    database_initialize_on_startup: bool = True
    jwt_secret: str = "development-only-change-me-32-bytes"
    chat_session_requests_per_minute: PositiveInt = 6
    chat_ip_requests_per_minute: PositiveInt = 18
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
