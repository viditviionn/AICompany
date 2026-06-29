"""Central configuration, loaded from environment / .env.

Every component reads from a single Settings instance so behavior is driven by
config, not code edits. Defaults are chosen so the app boots with zero external
services (SQLite + in-memory vectors + mock LLM)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM
    llm_provider: Literal["openai", "anthropic", "ollama", "mock"] = "mock"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_model: str = ""
    llm_temperature: float = 0.2
    # Ollama (local/self-hosted models — e.g. the shared VPS ollama container)
    ollama_url: str = ""  # e.g. http://ollama:11434
    ollama_model: str = "llama3.2:3b"

    # Persistence
    database_url: str = "sqlite+aiosqlite:///./aico.db"
    vector_backend: Literal["pgvector", "memory"] = "memory"
    embedding_dim: int = 1536

    # Queue / cache (A2A message bus)
    redis_url: str = ""
    a2a_max_attempts: int = 3  # deliveries before a message is dead-lettered

    # Human-in-the-loop
    human_approval: bool = False  # final review gate (after QA)
    plan_approval: bool = False  # plan gate (after CEO planning, before engineering)
    approval_timeout_seconds: int = 300  # fall back to the recommendation after this

    # GitHub
    open_real_pr: bool = False
    git_remote: str = "origin"

    # App
    log_level: str = "INFO"
    log_json: bool = False
    max_revisions: int = 2
    workspace_dir: str = "./workspace"

    # Engineering backend: how code gets written.
    #   "llm"       = built-in specialized engineers (default; single/multi-file via JSON)
    #   "aider"     = Aider OSS agent (repo-aware, multi-file, diff-based edits)
    #   "openhands" = OpenHands OSS agent (autonomous: writes code AND runs/debugs
    #                 it in the workspace — Devin-like). Each backend falls back to
    #                 "llm" if its tool isn't available, so it's safe to leave set.
    engineer_backend: Literal["llm", "aider", "openhands"] = "llm"
    aider_bin: str = "aider"           # path to the aider executable
    aider_model: str = ""              # model for aider (defaults to gpt-4o)
    aider_timeout_seconds: int = 600
    # OpenHands runs in its own interpreter (openhands-ai needs Python <=3.13),
    # so we shell out to a python that has it installed.
    openhands_python: str = ""         # path to a python with openhands-ai installed
    openhands_model: str = ""          # model for openhands (defaults to gpt-4o)
    openhands_max_iters: int = 60      # safety cap on autonomous agent steps
    openhands_timeout_seconds: int = 1200

    # Security
    api_key: str = ""  # empty -> auth disabled (dev). Set -> require X-API-Key.
    cors_origins: str = "*"  # comma-separated allowed origins for the dashboard

    # Reverse-proxy prefix the API is mounted under (e.g. "/api" behind nginx).
    # Empty in dev (served at root). Makes Swagger/OpenAPI emit correct URLs.
    root_path: str = ""

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()] or ["*"]

    def a2a_backend(self) -> str:
        """Durable Redis Streams when REDIS_URL is set, else in-process bus."""
        return "redis" if self.redis_url else "memory"

    def resolved_provider(self) -> str:
        """Auto-promote to a real provider if a key is present but provider=mock."""
        if self.llm_provider != "mock":
            return self.llm_provider
        if self.openai_api_key:
            return "openai"
        if self.anthropic_api_key:
            return "anthropic"
        return "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()
