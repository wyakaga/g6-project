"""Configuration management using Pydantic Settings."""

from typing import Any

from pydantic import Field, field_validator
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
    ollama_timeout: float = Field(
        default=3.0,
        description="Timeout in seconds for Ollama embedding calls",
    )
    embed_fallback_cooldown: float = Field(
        default=60.0,
        description="Cooldown in seconds before retrying Ollama after failure",
    )
    embed_model: str = Field(
        default="bge-m3",
        description="Embedding model served by the local Ollama instance",
    )
    embed_dim: int = Field(
        default=1024,
        description="Embedding vector dimension expected from the embedding model",
    )
    embed_api_key: str = Field(
        default="",
        description="API key for fallback OpenAI-compatible embedding service",
    )
    embed_api_base_url: str = Field(
        default="",
        description="Base URL for fallback OpenAI-compatible embedding service",
    )
    embed_api_model: str = Field(
        default="",
        description="Model name for fallback OpenAI-compatible embedding service",
    )
    embed_api_dim: int = Field(
        default=0,
        description="Vector dimension for API embedder (0 = unconstrained)",
    )
    deepseek_base_url: str = Field(
        default="https://api.deepseek.com/v1",
        description="OpenAI-compatible base URL for the language and vision model",
    )
    deepseek_model: str = Field(
        default="deepseek-v4.1-flash",
        description="Language and vision model identifier",
    )
    jev_model: str = Field(
        default="jev-1.14.0",
        description="Jev model identifier for typed judgments",
    )
    jev_url: str = Field(
        default="https://api.typesafe.ai/v1/systemone",
        description="Jev system-one endpoint",
    )
    clef_model: str = Field(default="", description="Optional Clef fallback model")
    clef_api_key: str = Field(default="", description="Optional Clef API key")
    clef_url: str = Field(default="", description="Optional Clef endpoint")
    phoenix_endpoint: str = Field(
        default="http://127.0.0.1:6006/v1/traces",
        description="OTLP HTTP endpoint for Phoenix tracing; empty disables export",
    )
    phoenix_project: str = Field(
        default="close-the-books",
        description="Phoenix project name sent as x-project-name",
    )
    phoenix_batch: bool = Field(
        default=True,
        description="Use a batch span processor for the OTLP exporter",
    )
    phoenix_user: str = Field(default="", description="Phoenix basic-auth user")
    phoenix_password: str = Field(default="", description="Phoenix basic-auth password")
    checkpoints_path: str = Field(
        default="data/checkpoints.db",
        description="LangGraph checkpoint database path",
    )
    packets_dir: str = Field(
        default="data/packets",
        description="Directory for closing audit packets",
    )
    spans_path: str = Field(
        default="data/spans.db",
        description="SQLite mirror of OpenTelemetry spans for the trace page",
    )
    uploads_dir: str = Field(
        default="data/uploads",
        description="Directory for uploaded source documents",
    )
    wiki_dir: str = Field(
        default="data/wiki",
        description="Directory to mirror compiled policy wiki markdown files",
    )
    ui_password: str = Field(
        default="admin",
        description="Reviewer password while the user table is being migrated",
    )
    manager_password: str = Field(
        default="",
        description="Optional data-manager password",
    )
    auth_disabled: bool = Field(
        default=False,
        description="Development-only auth bypass; refused in production",
    )
    session_hours: int = Field(
        default=168,
        description="Session cookie lifetime in hours",
    )
    llm_price_in: float | None = Field(
        default=None,
        description="Input token price in USD per million tokens",
    )
    llm_price_out: float | None = Field(
        default=None,
        description="Output token price in USD per million tokens",
    )
    chat_daily_tokens: int = Field(
        default=100_000,
        description="Daily chat token quota; zero disables the limit",
    )
    chat_weekly_tokens: int = Field(
        default=600_000,
        description="Weekly chat token quota; zero disables the limit",
    )
    environment: str = Field(
        default="development",
        description="Runtime environment (development, staging, production)",
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed CORS origin domains",
    )
    cookie_secure: bool | None = Field(
        default=None,
        description=(
            "Whether session cookies require HTTPS. If None, auto-detected from "
            "environment."
        ),
    )
    cookie_samesite: str | None = Field(
        default=None,
        description=(
            "Session cookie SameSite policy ('lax', 'none', 'strict'). "
            "If None, auto-detected."
        ),
    )
    host: str = Field(
        default="127.0.0.1",
        description="Server bind host",
    )
    port: int = Field(
        default=8000,
        description="Server bind port",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> list[str]:
        """Parse CORS origins from comma-separated string or list.

        Args:
            v: Input origins value.

        Returns:
            List of allowed origin URLs.
        """
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                import json
                from contextlib import suppress

                with suppress(json.JSONDecodeError, ValueError):
                    parsed = json.loads(v)
                    if isinstance(parsed, list):
                        return [str(item) for item in parsed]
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        if isinstance(v, (list, tuple)):
            return list(v)
        return ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def sync_database_url(self) -> str:
        """Return a synchronous PostgreSQL DSN for the graph engine.

        Returns:
            PostgreSQL URL using the psycopg driver.
        """
        url = self.database_url
        for suffix in ("+asyncpg", "+psycopg", "+psycopg2"):
            url = url.replace(suffix, "")
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        return url


settings = Settings()
