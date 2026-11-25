"""Application settings, loaded from environment / .env."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Escalation Agent v2"
    db_path: str = "data/escalation.db"
    # Origins allowed to call the API (the React UI in dev). "*" is fine for local dev.
    cors_origins: list[str] = ["*"]

    # ── LLM (classifier + reply + extraction agents) ──────────────────────────
    openai_api_key: str = ""
    openai_base_url: str | None = None  # optional Azure / OpenAI-compatible endpoint
    openai_model: str = "gpt-4o-mini"
    # Brand name used to sign off auto-replies.
    company_name: str = "Customer Support"

    # ── Booking reference data (identity resolution) ──────────────────────────
    bookings_csv_path: str = "data/booking_detail.csv"
    bookings_db_path: str = "data/bookings.db"

    # ── RCA agent ─────────────────────────────────────────────────────────────
    rca_data_mode: str = "fixtures"  # "fixtures" (offline samples) | "live" (real APIs)
    rca_fixtures_dir: str = "data/rca_fixtures"
    playbook_path: str = "data/CRT Playbook (GWorkflow).xlsx"
    openai_rca_model: str = "gpt-4o-mini"  # tool-calling + structured outputs; set a stronger model via OPENAI_RCA_MODEL where the key allows
    rca_max_iters: int = 8
    rca_http_timeout: float = 30.0
    # Live endpoints + auth (used only when rca_data_mode == "live").
    aisummary_url: str = "https://api.example.com/aisummary/summary_data"
    aisummary_api_key: str = ""
    casesummary_email_url: str = "https://api.example.com/casesummary/email"
    casesummary_chat_url: str = "https://api.example.com/casesummary/chat"
    casesummary_insurer_url: str = "https://api.example.com/casesummary/insurer"
    casesummary_token: str = ""
    ticket_list_url: str = "https://api.example.com/tickets/list"
    ticket_log_url: str = "https://api.example.com/tickets/log"
    ticket_app: str = "demo-app"
    ticket_token: str = ""

    # ── Source connector (scrape / metrics / comment microservices) ───────────
    # The connector runs as its own processes (see source_connector/). We reach
    # the three services over HTTP. Collector is 8001 (this app owns 8000).
    connector_collector_url: str = "http://localhost:8001"
    connector_metrics_url: str = "http://localhost:8003"
    connector_comment_url: str = "http://localhost:8002"
    connector_api_key: str = ""  # sent as X-API-Key header only when non-empty
    connector_http_timeout: float = 120.0  # a /collect call is a full browser scrape


settings = Settings()
