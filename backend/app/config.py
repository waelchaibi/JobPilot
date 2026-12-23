from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_name: str = "JobPilot"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    database_url: str = "postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    llm_provider: str = "fixture"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    llm_timeout_seconds: float = 60
    llm_max_retries: int = 2
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = False
    celery_task_time_limit: int = 600
    celery_task_soft_time_limit: int = 540
    discovery_cron_hour: int = 6
    discovery_cron_minute: int = 17
    follow_up_cron_hour: int = 7
    follow_up_cron_minute: int = 23
    weekly_report_cron_day: int = 1
    weekly_report_cron_hour: int = 7
    weekly_report_cron_minute: int = 41
    document_storage_dir: str = "data/documents"
    document_max_bytes: int = 5_242_880
    search_source_concurrency: int = 4
    search_max_jobs_to_analyze: int = 80
    saved_search_cron_minute: int = 11
    auth_enabled: bool = False
    auth_username: str = "owner"
    auth_password: str | None = None
    auth_password_hash: str | None = None
    auth_session_secret: str = "dev-only-change-me"
    auth_session_hours: int = 12
    auth_cookie_name: str = "jobpilot_session"
    cookie_secure: bool = False

    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
