from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{(BASE_DIR / 'twiggy.db').as_posix()}"
    dataset_dir: str = str((BASE_DIR.parent / "twiggy_genie_v1" / "twiggy_genie_v1"))

    # Delivery ETA assumptions
    avg_delivery_speed_kmph: float = 22.0
    pickup_buffer_minutes: int = 5

    # Safety & confirmation rules
    confirmation_ttl_minutes: int = 10
    high_value_threshold_inr: int = 2000

    # Order simulator auto-advance (0 = manual advance via API/tool, >0 = seconds per state)
    auto_advance_seconds: int = 0

    # Auth
    token_ttl_days: int = 30

    # LLM settings (OpenAI-compatible client)
    openai_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str | None = None
    llm_input_cost_per_1m: float = 0.15
    llm_output_cost_per_1m: float = 0.60


settings = Settings()
