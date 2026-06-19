"""Central configuration (pydantic-settings).

Everything tunable lives here so the spine stays deterministic and auditable.
Azure OpenAI is a pure config swap via OPENAI_BASE_URL.
"""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # OpenAI
    openai_api_key: str = ""
    openai_base_url: str | None = None
    model_triage: str = "gpt-4o-mini"
    model_reason: str = "gpt-4o"

    # RCA loop bounds (spec §4.1)
    confidence_threshold: float = 0.75
    max_investigation_iters: int = 4

    # DB paths
    identity_db_path: str = "data/identity.db"
    trace_db_path: str = "data/trace.db"

    # MCP
    mcp_transport: str = "stdio"
    # "stdio" = investigator reaches tools over a real MCP subprocess (auto-falls back to
    # "direct" if the subprocess can't start); "direct" = call the service layer in-process.
    mcp_mode: str = "stdio"

    # Behaviour
    use_stub_llm: bool = False

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key) and not self.use_stub_llm


settings = Settings()
