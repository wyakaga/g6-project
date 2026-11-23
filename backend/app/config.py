"""Configuration management using Pydantic Settings."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings schema."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+asyncpg://lokality:lokality@localhost:5432/lokality",
        description="Async PostgreSQL connection string",
    )
    secret_key: str = Field(
        default="local_insecure_development_secret_key_32bytes",
        description="Secret key for signing sessions and tokens",
    )
    session_cookie_name: str = Field(
        default="lokality_session",
        description="Name of the HTTP-only session cookie",
    )
    deepseek_api_key: str = Field(
        default="",
        description="Bearer token or API key for DeepSeek language/vision model",
    )
    netra_api_key: str = Field(
        default="",
        description="API key for Netra Runtime OCR & Vision model",
    )
    netra_base_url: str = Field(
        default="https://api.netraruntime.com/v1",
        description="Base URL for Netra Runtime API",
    )
    netra_model: str = Field(
        default="deepseek/deepseek-v4.1-flash",
        description="Model identifier for Netra OCR & Vision",
    )
    jev_api_key: str = Field(
        default="",
        description="API key for Jev typed judgment engine",
    )
    hub_bearer_token: str = Field(
        default="",
        description="Hub token for dynamic per-project model access",
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL for local Ollama embedding service",
    )
    environment: str = Field(
        default="development",
        description="Runtime environment (development, staging, production)",
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed CORS origin domains",
    )
    host: str = Field(
        default="127.0.0.1",
        description="Server bind host",
    )
    port: int = Field(
        default=8000,
        description="Server bind port",
    )


settings = Settings()
