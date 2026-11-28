from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RAG_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "rag-service"
    app_env: str = "dev"

    knowledge_base_url: str = "http://localhost:8080"
    knowledge_timeout_seconds: float = 10.0

    ollama_base_url: str = "http://localhost:11434"
    embedding_model: str = "qwen3-embedding:0.6b"
    chat_model: str = "qwen3:4b"
    chat_provider: Literal["ollama", "groq"] = "ollama"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "qwen/qwen3.8-27b"
    groq_base_url: str = "https://api.groq.com/openai/v1/"
    # Per request to the model providers (Groq chat; Ollama chat and embeddings).
    chat_timeout_seconds: float = 60.0
    chat_num_ctx: int = 4096
    chat_num_predict: int = 256
    chat_temperature: float = 0.1
    chat_think: bool = False
    # Upper bound on model calls for one chat-summary request; long chats are summarized
    # from their most recent part. With the default chat_timeout_seconds (60 s) this
    # stays under the gateway's 300 s proxy timeout.
    chat_summary_max_calls: int = Field(default=4, ge=1)
    query_instruction_prefix: str = (
        "Instruct: Given a question, retrieve notes that answer it\nQuery:"
    )

    chroma_path: str = "./data/chroma"
    chroma_collection_name: str = "notes"

    chunk_size_tokens: int = 400
    chunk_overlap_tokens: int = 50
    tokenizer_name: str = "Qwen/Qwen3-Embedding-0.6B"
    tokenizer_revision: str = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
    retrieval_top_k_default: int = 4
    retrieval_min_score: float = 0.4  # only for chunks without a keyword match

    log_format: str = "text"  # "text" or "json"
    metrics_port: int | None = None  # serves Prometheus metrics on this port; unset disables them

    rabbitmq_enabled: bool = True
    rabbitmq_host: str = "localhost"
    rabbitmq_port: int = 5672
    rabbitmq_username: str = "bluesbird"
    rabbitmq_password: str = "password"
    rabbitmq_heartbeat_seconds: int = 300
    events_exchange: str = "notes.events"
    events_queue: str = "rag.note-events"
    events_dead_letter_exchange: str = "notes.events.dlx"
    events_dead_letter_queue: str = "rag.note-events.dlq"
    events_max_attempts: int = 3
    events_retry_backoff_seconds: float = 2.0
    # Safety net for events that were dead-lettered or missed: hash-based, so cheap when nothing changed.
    reconcile_interval_seconds: float = 900.0  # 0 disables periodic reconciliation
    reconcile_initial_delay_seconds: float = 30.0

    @model_validator(mode="after")
    def validate_chat_provider(self) -> "Settings":
        if self.chat_provider == "groq" and not self.groq_api_key.get_secret_value().strip():
            raise ValueError("RAG_GROQ_API_KEY is required when RAG_CHAT_PROVIDER=groq")
        return self

    @property
    def indexing_version(self) -> str:
        return (
            f"v1|chunk={self.chunk_size_tokens}|overlap={self.chunk_overlap_tokens}"
            f"|embed={self.embedding_model}|tokenizer={self.tokenizer_name}@{self.tokenizer_revision}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
